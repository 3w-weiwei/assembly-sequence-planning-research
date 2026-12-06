"""
PDF 提取器 — 从 PDF 文件中提取文本和图片，并切分为文本块
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import fitz  # PyMuPDF

try:
    from PIL import Image
except ImportError:
    raise ImportError("请安装 Pillow: pip install pillow")

try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except ImportError:
    from langchain.text_splitter import RecursiveCharacterTextSplitter  # type: ignore

from ..config import PDFConfig
from ..models import PDFResult, SourceRef, TextChunk

logger = logging.getLogger(__name__)


class PDFExtractor:
    """从 PDF 提取文本、图片，并切分为文本块"""

    def __init__(self, config: Optional[PDFConfig] = None):
        self.config = config or PDFConfig()

    # ---- 公开 API ----

    def extract(self, filepath: str) -> PDFResult:
        """处理单个 PDF 文件"""
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"PDF 文件不存在: {filepath}")

        logger.info(f"处理 PDF: {filepath}")

        raw = self._extract_with_pymupdf(filepath)
        chunks = self._chunk_text(raw)

        return PDFResult(
            file_path=filepath,
            file_name=Path(filepath).name,
            num_pages=raw["metadata"].get("num_pages", 0),
            text=raw["text"],
            chunks=chunks,
            images=raw.get("images", []),
            metadata=raw["metadata"],
        )

    # ---- 内部实现 ----

    def _extract_with_pymupdf(self, filepath: str) -> Dict[str, Any]:
        """使用 PyMuPDF 提取文本和图片"""
        pdf_name = Path(filepath).stem
        all_text: List[str] = []
        all_images: List[Dict[str, Any]] = []
        per_page_texts: List[str] = []
        per_page_images: List[List[str]] = []

        doc = fitz.open(filepath)
        metadata = {
            "title": doc.metadata.get("title", ""),
            "author": doc.metadata.get("author", ""),
            "num_pages": len(doc),
            "filepath": filepath,
        }

        for page_num in range(len(doc)):
            page = doc[page_num]
            page_text = page.get_text("text", sort=True) if self.config.preserve_layout else page.get_text()
            page_text = page_text or ""
            per_page_texts.append(page_text)
            if page_text.strip():
                all_text.append(page_text)

            page_img_names: List[str] = []
            if self.config.extract_images:
                page_imgs = self._extract_images(page, page_num, pdf_name)
                all_images.extend(page_imgs)
                page_img_names = [im.get("filename") or os.path.basename(im.get("path", "")) for im in page_imgs]
            per_page_images.append(page_img_names)

        doc.close()

        return {
            "text": "\n".join(t for t in all_text if t),
            "metadata": metadata,
            "images": all_images,
            "per_page_texts": per_page_texts,
            "per_page_images": per_page_images,
        }

    def _extract_images(self, page: fitz.Page, page_num: int, pdf_name: str) -> List[Dict[str, Any]]:
        """提取单页中的图片"""
        images = []
        for img_index, img_info in enumerate(page.get_images(full=True)):
            try:
                xref = img_info[0]
                base_image = page.parent.extract_image(xref)
                image_bytes = base_image["image"]

                pil_img = Image.open(BytesIO(image_bytes))
                w, h = pil_img.size
                if w < self.config.min_image_size or h < self.config.min_image_size:
                    continue

                filename = f"_page_{page_num}_Picture_{img_index + 1}.{self.config.image_format}"
                # 图片保存到配置的输出目录（由管线创建）
                images.append({
                    "id": f"IMAGE_P{page_num + 1}_{img_index + 1}",
                    "path": filename,
                    "filename": filename,
                    "page": page_num + 1,
                    "width": w,
                    "height": h,
                    "format": self.config.image_format,
                    "bytes": image_bytes,
                })
            except Exception as e:
                logger.warning(f"提取图片失败 (page {page_num + 1}, img {img_index}): {e}")
        return images

    def _chunk_text(self, raw: Dict[str, Any]) -> List[TextChunk]:
        """Split extracted text into source-layer chunks with page and offsets."""
        per_page_texts: List[str] = raw.get("per_page_texts", [])
        per_page_images: List[List[str]] = raw.get("per_page_images", [])
        filepath = raw.get("metadata", {}).get("filepath", "")
        file_key = hashlib.md5(filepath.encode("utf-8")).hexdigest()[:12]

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.config.chunk_size,
            chunk_overlap=self.config.chunk_overlap,
            separators=self.config.separators if self.config.separators else None,
        )

        chunks: List[TextChunk] = []
        for page_idx, page_text in enumerate(per_page_texts):
            page_text = page_text or ""
            page_imgs = per_page_images[page_idx] if page_idx < len(per_page_images) else []
            raw_chunks = splitter.split_text(page_text)

            if not raw_chunks and page_imgs:
                chunk_id = hashlib.md5(f"{file_key}:p{page_idx}:img_only".encode("utf-8")).hexdigest()
                chunks.append(TextChunk(
                    chunk_id=chunk_id,
                    text="",
                    page=page_idx + 1,
                    images=page_imgs,
                    source=SourceRef(
                        source_type="document_chunk",
                        source_id=chunk_id,
                        locator=f"page_{page_idx + 1}",
                        metadata={"char_offset_start": 0, "char_offset_end": 0},
                    ),
                ))
                continue

            m = len(raw_chunks)
            k = len(page_imgs)
            cursor = 0
            for j, raw_chunk in enumerate(raw_chunks):
                start = page_text.find(raw_chunk, cursor)
                if start < 0:
                    start = cursor
                end = start + len(raw_chunk)
                cursor = max(end, cursor)
                ch_text = re.sub(r"\s+", " ", raw_chunk).strip()
                imgs_for_chunk = []
                if k > 0 and m > 0:
                    img_start = (j * k) // m
                    img_end = ((j + 1) * k) // m
                    imgs_for_chunk = page_imgs[img_start:img_end]
                chunk_id = hashlib.md5(f"{file_key}:p{page_idx}:c{j}:{start}:{end}".encode("utf-8")).hexdigest()
                chunks.append(TextChunk(
                    chunk_id=chunk_id,
                    text=ch_text,
                    page=page_idx + 1,
                    images=imgs_for_chunk,
                    source=SourceRef(
                        source_type="document_chunk",
                        source_id=chunk_id,
                        locator=f"page_{page_idx + 1}:{start}-{end}",
                        text_excerpt=ch_text[:300],
                        metadata={"char_offset_start": start, "char_offset_end": end},
                    ),
                ))

        return chunks
