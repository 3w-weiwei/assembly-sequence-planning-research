"""LLM extractor for ontology-grounded process entities.

Supports two backends:
1. OpenAI-compatible Chat Completions API when api_key/base_url are provided.
2. The previous langextract + Ollama path as a local fallback.
"""

from __future__ import annotations

import json
import logging
import re
import textwrap
from typing import Any, Dict, List, Optional

from ..config import ExtractionConfig, LLMConfig
from ..models import ExtractedEntity, ExtractionResult, OpenKnowledgeRelation, SourceRef

logger = logging.getLogger(__name__)
REMOTE_MAX_ATTEMPTS = 3

DEFAULT_EXTRACTION_PROMPT = textwrap.dedent(
    """
    你是面向机械装配工艺知识图谱构建的结构化抽取器。请用“双轨”方式处理文本：
    1. 固定字段抽取：只从给定文本中抽取原文中连续出现的片段，禁止改写、概括或凭空补全。
    2. 开放知识保留：保留固定字段之外仍有价值的事实、约束、属性、影响、条件、注意事项或经验性知识。开放知识不需要分配具体关系 label，只保留原文关系短语和证据句。

    固定字段允许的 extraction_class 只有：
    - step_no：步骤编号，例如“步骤1”“1.”
    - step_title：步骤标题或一句话概述
    - material_or_part：物料、零件、标准件、装配对象
    - equipment_or_agent：设备、机构、工具、工装、末端执行器
    - workstation_or_position：工位、位置、站点
    - action_or_process：动作或工艺过程，例如上料、抓取、放置、装入、插入、拧紧、焊接、压装
    - parameter_or_datapoint：参数、工艺数据、检测结果
    - data_sink：数据存储或输出去向

    返回 JSON，格式必须为：
    {
      "extractions": [
        {"extraction_class": "...", "extraction_text": "原文连续片段", "char_interval": {"start": 0, "end": 2}}
      ],
      "open_knowledge": [
        {
          "head": "实体或概念原文",
          "predicate_text": "原文中的关系/属性/影响短语，不要归一化为固定label",
          "tail": "实体或概念原文",
          "evidence_text": "能够支撑该关系的原文连续片段",
          "confidence": 0.0
        }
      ]
    }
    开放知识规则：
    - 只抽取文本明确表达的信息，不要补常识。
    - head、tail、predicate_text 应尽量使用原文词语。
    - evidence_text 必须是原文连续片段。
    - 不要输出 HAS_ACTION、USES_TOOL、CAUSES 等关系 label；具体语义放在 predicate_text。
    - 如果某条信息已经完全由固定字段覆盖，通常不必重复放入 open_knowledge，除非它包含额外条件、参数、影响或注意事项。
    如果没有可抽取内容，返回 {"extractions": [], "open_knowledge": []}。
    """
).strip()


class LLMExtractor:
    """Extract structured process entities from text chunks."""

    def __init__(self, llm_config: Optional[LLMConfig] = None, extraction_config: Optional[ExtractionConfig] = None):
        self.llm_config = llm_config or LLMConfig()
        self.extraction_config = extraction_config or ExtractionConfig()
        self._client = None

    def _build_extraction_prompt(self) -> str:
        if self.extraction_config.enable_open_knowledge:
            return DEFAULT_EXTRACTION_PROMPT
        return textwrap.dedent(
            """
            你是面向机械装配工艺知识图谱构建的结构化抽取器。请只从给定文本中抽取原文中连续出现的片段，禁止改写、概括或凭空补全。

            允许的 extraction_class 只有：
            - step_no：步骤编号，例如“步骤1”“1.”
            - step_title：步骤标题或一句话概述
            - material_or_part：物料、零件、标准件、装配对象
            - equipment_or_agent：设备、机构、工具、工装、末端执行器
            - workstation_or_position：工位、位置、站点
            - action_or_process：动作或工艺过程，例如上料、抓取、放置、装入、插入、拧紧、焊接、压装
            - parameter_or_datapoint：参数、工艺数据、检测结果
            - data_sink：数据存储或输出去向

            返回 JSON，格式必须为：
            {
              "extractions": [
                {"extraction_class": "...", "extraction_text": "原文连续片段", "char_interval": {"start": 0, "end": 2}}
              ]
            }
            如果没有可抽取内容，返回 {"extractions": []}。
            """
        ).strip()

    def extract_from_text(
        self,
        text: str,
        chunk_id: str = "",
        file_path: str = "",
        examples: Optional[List[Dict[str, Any]]] = None,
    ) -> ExtractionResult:
        if not text.strip():
            return ExtractionResult(text=text)

        if self._use_openai_compatible():
            return self._extract_openai_compatible(text=text, chunk_id=chunk_id, file_path=file_path)

        return self._extract_with_langextract(text=text, chunk_id=chunk_id, file_path=file_path, examples=examples)

    def _use_openai_compatible(self) -> bool:
        return bool(self.llm_config.api_key and self.llm_config.base_url and self.llm_config.model)

    def _get_client(self):
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise ImportError("openai 未安装。使用远程 OpenAI-compatible API 请先运行: pip install openai") from exc
            self._client = OpenAI(
                api_key=self.llm_config.api_key,
                base_url=self.llm_config.base_url,
                timeout=60.0,
                max_retries=0,
            )
        return self._client

    def _extract_openai_compatible(self, text: str, chunk_id: str, file_path: str) -> ExtractionResult:
        client = self._get_client()
        prompt = self._build_extraction_prompt()
        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": f"请抽取以下文本：\n\n{text}"},
        ]
        try:
            last_error: Optional[Exception] = None
            for attempt in range(1, REMOTE_MAX_ATTEMPTS + 1):
                try:
                    # Some OpenAI-compatible models reject json_object even
                    # though they reliably follow an explicit JSON prompt.
                    # Avoid a guaranteed 400 before every real request and
                    # bound the generated payload for predictable latency.
                    resp = client.chat.completions.create(
                        model=self.llm_config.model,
                        messages=messages,
                        temperature=0,
                        max_tokens=2048,
                    )
                    raw = resp.choices[0].message.content or ""
                    if not raw.strip():
                        raise ValueError("remote LLM returned an empty response")
                    payload = self._parse_json(raw)
                    return self._payload_to_result(payload, text=text, chunk_id=chunk_id, file_path=file_path)
                except Exception as exc:
                    last_error = exc
                    logger.warning(
                        "Remote LLM extraction attempt %s/%s failed for chunk %s: %s",
                        attempt,
                        REMOTE_MAX_ATTEMPTS,
                        chunk_id,
                        exc,
                    )
            if last_error is not None:
                raise last_error
            raise RuntimeError("remote LLM extraction failed without an error")
        except Exception as e:
            logger.warning("Remote LLM extraction failed for chunk %s: %s", chunk_id, e)
            return ExtractionResult(
                text=text,
                metadata={"extraction_status": "failed", "error": str(e)},
            )

    def _extract_with_langextract(
        self,
        text: str,
        chunk_id: str = "",
        file_path: str = "",
        examples: Optional[List[Dict[str, Any]]] = None,
    ) -> ExtractionResult:
        try:
            import langextract as lx
        except ImportError as exc:
            raise ImportError("langextract 未安装。使用本地 Ollama fallback 请运行: pip install langextract") from exc

        cfg = lx.Configuration(model_id=self.llm_config.ollama_model, base_url=self.llm_config.ollama_base_url)
        example_objs = []
        if examples:
            for ex in examples:
                example_objs.append(lx.data.ExampleData(
                    text=ex["text"],
                    extractions=[lx.data.Extraction(extraction_class=e["class"], extraction_text=e["text"]) for e in ex.get("extractions", [])],
                ))

        try:
            result = lx.extract(
                configuration=cfg,
                prompt=self._build_extraction_prompt(),
                text=text,
                examples=example_objs if example_objs else None,
            )
        except Exception as e:
            logger.warning("Local LLM extraction failed: %s", e)
            return ExtractionResult(text=text)

        entities: List[ExtractedEntity] = []
        if hasattr(result, "extractions"):
            for extr in result.extractions:
                ec = extr.extraction_class if hasattr(extr, "extraction_class") else extr.get("extraction_class", "")
                et = extr.extraction_text if hasattr(extr, "extraction_text") else extr.get("extraction_text", "")
                ci = None
                if hasattr(extr, "char_interval") and extr.char_interval:
                    ci_obj = getattr(extr, "char_interval", None)
                    if ci_obj:
                        ci = {"start": ci_obj.start_pos, "end": ci_obj.end_pos}
                entities.append(self._make_entity(ec, et, ci, text, chunk_id, file_path))
        return ExtractionResult(text=text, extractions=entities)

    def _payload_to_result(self, payload: Dict[str, Any], text: str, chunk_id: str, file_path: str) -> ExtractionResult:
        raw_items = payload.get("extractions", []) if isinstance(payload, dict) else []
        entities: List[ExtractedEntity] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            ec = str(item.get("extraction_class", "")).strip()
            et = str(item.get("extraction_text", "")).strip()
            ci = item.get("char_interval") if isinstance(item.get("char_interval"), dict) else None
            entity = self._make_entity(ec, et, ci, text, chunk_id, file_path)
            if entity:
                entities.append(entity)
        open_knowledge = self._payload_to_open_knowledge(payload, text, chunk_id, file_path)
        return ExtractionResult(text=text, extractions=entities, open_knowledge=open_knowledge)

    def _make_entity(self, ec: str, et: str, ci: Optional[Dict[str, int]], text: str, chunk_id: str, file_path: str) -> Optional[ExtractedEntity]:
        allowed = set(self.extraction_config.extraction_classes)
        if ec not in allowed or not et:
            return None
        if et not in text:
            return None
        start = text.find(et)
        end = start + len(et)
        if ci and isinstance(ci.get("start"), int) and isinstance(ci.get("end"), int):
            cstart, cend = ci["start"], ci["end"]
            if 0 <= cstart <= cend <= len(text) and text[cstart:cend] == et:
                start, end = cstart, cend
        source = SourceRef(
            source_type="document_chunk",
            source_id=chunk_id,
            locator=f"{file_path}:{start}-{end}" if file_path else f"{start}-{end}",
            text_excerpt=et,
            metadata={"char_offset_start": start, "char_offset_end": end, "llm_backend": "openai_compatible" if self._use_openai_compatible() else "langextract"},
        )
        return ExtractedEntity(extraction_class=ec, extraction_text=et, char_interval={"start": start, "end": end}, source=source)

    def _payload_to_open_knowledge(
        self,
        payload: Dict[str, Any],
        text: str,
        chunk_id: str,
        file_path: str,
    ) -> List[OpenKnowledgeRelation]:
        if not self.extraction_config.enable_open_knowledge or not isinstance(payload, dict):
            return []
        raw_items = payload.get("open_knowledge", [])
        if not isinstance(raw_items, list):
            return []

        relations: List[OpenKnowledgeRelation] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            rel = self._make_open_relation(item, text, chunk_id, file_path)
            if rel:
                relations.append(rel)
        return relations

    def _make_open_relation(
        self,
        item: Dict[str, Any],
        text: str,
        chunk_id: str,
        file_path: str,
    ) -> Optional[OpenKnowledgeRelation]:
        head = str(item.get("head", "")).strip()
        tail = str(item.get("tail", "")).strip()
        predicate_text = str(item.get("predicate_text", "")).strip()
        evidence_text = str(item.get("evidence_text", "")).strip()
        if not head or not tail or not predicate_text or not evidence_text:
            return None
        if evidence_text not in text:
            return None
        try:
            confidence = float(item.get("confidence", 0.7))
        except (TypeError, ValueError):
            confidence = 0.7
        confidence = max(0.0, min(1.0, confidence))
        if confidence < self.extraction_config.min_open_confidence:
            return None

        start = text.find(evidence_text)
        end = start + len(evidence_text)
        source = SourceRef(
            source_type="document_chunk",
            source_id=chunk_id,
            locator=f"{file_path}:{start}-{end}" if file_path else f"{start}-{end}",
            text_excerpt=evidence_text,
            metadata={
                "char_offset_start": start,
                "char_offset_end": end,
                "llm_backend": "openai_compatible" if self._use_openai_compatible() else "langextract",
                "open_knowledge": True,
            },
        )
        return OpenKnowledgeRelation(
            head=head,
            tail=tail,
            predicate_text=predicate_text,
            evidence_text=evidence_text,
            sigma=source,
            confidence=confidence,
            relation_type=self.extraction_config.open_relation_type,
        )

    @staticmethod
    def _parse_json(raw: str) -> Dict[str, Any]:
        candidates = [raw]
        match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw)
        if match:
            candidates.append(match.group(1))
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            candidates.append(raw[start : end + 1])

        for candidate in dict.fromkeys(candidates):
            try:
                payload = json.loads(candidate)
                if isinstance(payload, dict):
                    return payload
            except json.JSONDecodeError:
                continue

        try:
            from json_repair import loads as repair_json
        except ImportError:
            repair_json = None
        if repair_json is not None:
            for candidate in dict.fromkeys(candidates):
                try:
                    payload = repair_json(candidate)
                    if isinstance(payload, dict):
                        return payload
                except Exception:
                    continue

        raise ValueError("remote LLM response does not contain valid JSON")

    def extract_from_chunks(self, texts: List[str], chunk_ids: Optional[List[str]] = None, file_path: str = "") -> List[ExtractionResult]:
        results = []
        for i, text in enumerate(texts):
            chunk_id = chunk_ids[i] if chunk_ids and i < len(chunk_ids) else f"chunk_{i}"
            logger.debug("Extracting chunk %s/%s: %s", i + 1, len(texts), chunk_id[:16])
            results.append(self.extract_from_text(text, chunk_id=chunk_id, file_path=file_path))
        logger.info("LLM extraction completed: %s chunks, %s entities", len(texts), sum(len(r.extractions) for r in results))
        return results
