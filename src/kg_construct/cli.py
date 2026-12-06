#!/usr/bin/env python3
"""
知识图谱构建管线 — CLI 入口

用法:
    # 处理单个 PDF
    python -m kg_construct example.pdf

    # 处理多个文件
    python -m kg_construct file1.pdf file2.stp image.png

    # 指定输出目录
    python -m kg_construct --output ./output file.pdf

    # 导出到 Neo4j
    python -m kg_construct --neo4j file.pdf

    # 仅处理特定类型
    python -m kg_construct --no-step --no-image file.pdf

    # 查看帮助
    python -m kg_construct --help
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

# 确保能导入同包模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kg_construct.config import (
    PipelineConfig, Neo4jConfig, LLMConfig,
    PDFConfig, ImageConfig, STEPConfig, ExtractionConfig,
)
from kg_construct.pipeline import Pipeline

logger = logging.getLogger("kg_construct")


def setup_logging(debug: bool = False) -> None:
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="知识图谱构建管线 — 从多源文件（PDF/图片/STEP）构建 Neo4j 知识图谱",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  kg-construct assembly_process.pdf
  kg-construct --output ./kg_out --neo4j doc.pdf image.jpg model.stp
  kg-construct --no-step --chunk-size 800 report.pdf
        """,
    )

    p.add_argument("files", nargs="+", help="要处理的文件路径")
    p.add_argument("--output", "-o", default="./kg_output", help="输出目录 (默认: ./kg_output)")

    # 阶段开关
    stage = p.add_argument_group("阶段开关")
    stage.add_argument("--no-pdf", action="store_true", help="禁用 PDF 处理")
    stage.add_argument("--no-image", action="store_true", help="禁用图片处理")
    stage.add_argument("--no-step", action="store_true", help="禁用 STEP 模型处理")
    stage.add_argument("--no-extraction", action="store_true", help="禁用 LLM 抽取")
    stage.add_argument("--no-open-knowledge", action="store_true", help="禁用固定本体之外的开放知识抽取")
    stage.add_argument("--no-neo4j", action="store_true", help="禁用 Neo4j 导出")

    # Neo4j
    neo4j = p.add_argument_group("Neo4j 连接")
    neo4j.add_argument("--neo4j", action="store_true", help="启用 Neo4j 导出")
    neo4j.add_argument("--neo4j-uri", default="bolt://localhost:7687")
    neo4j.add_argument("--neo4j-user", default="neo4j")
    neo4j.add_argument("--neo4j-password", default=os.environ.get("KG_NEO4J_PASSWORD", ""))
    neo4j.add_argument("--neo4j-database", default="test")

    # LLM
    llm = p.add_argument_group("LLM 配置")
    llm.add_argument("--api-key", default=os.environ.get("KG_LLM_API_KEY", ""), help="OpenAI-compatible API key; prefer env KG_LLM_API_KEY")
    llm.add_argument("--base-url", default=os.environ.get("KG_LLM_BASE_URL", ""), help="OpenAI-compatible base URL")
    llm.add_argument("--model", default=os.environ.get("KG_LLM_MODEL", "qwen3.6-flash"), help="Remote text/vision model name")
    llm.add_argument("--ollama-model", default=os.environ.get("KG_OLLAMA_MODEL", "qwen3:8b"), help="文本抽取模型 (Ollama fallback)")
    llm.add_argument("--ollama-vl-model", default=os.environ.get("KG_OLLAMA_VL_MODEL", "qwen3-vl:8b"), help="视觉模型 (Ollama fallback)")
    llm.add_argument("--ollama-url", default=os.environ.get("KG_OLLAMA_BASE_URL", "http://localhost:11434"), help="Ollama 服务地址")

    # PDF /
    pdf = p.add_argument_group("PDF 处理")
    pdf.add_argument("--chunk-size", type=int, default=1200, help="文本块大小 (默认: 1200)")
    pdf.add_argument("--chunk-overlap", type=int, default=200, help="文本块重叠 (默认: 200)")
    pdf.add_argument("--no-extract-images", action="store_true", help="不提取 PDF 中的图片")

    # 调试
    p.add_argument("--debug", action="store_true", help="启用调试日志")

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    setup_logging(args.debug)

    # 构建配置
    config = PipelineConfig(
        output_dir=args.output,
        enable_pdf=not args.no_pdf,
        enable_image=not args.no_image,
        enable_step=not args.no_step,
        enable_llm_extraction=not args.no_extraction,
        enable_neo4j_export=not args.no_neo4j,
        export_to_neo4j=args.neo4j,
        debug=args.debug,
        neo4j=Neo4jConfig(
            uri=args.neo4j_uri,
            username=args.neo4j_user,
            password=args.neo4j_password,
            database=args.neo4j_database,
        ),
        llm=LLMConfig(
            api_key=args.api_key,
            base_url=args.base_url,
            model=args.model,
            ollama_model=args.ollama_model,
            ollama_vl_model=args.ollama_vl_model,
            ollama_base_url=args.ollama_url,
        ),
        pdf=PDFConfig(
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
            extract_images=not args.no_extract_images,
        ),
        image=ImageConfig(),
        step=STEPConfig(),
        extraction=ExtractionConfig(
            enable_open_knowledge=not args.no_open_knowledge,
        ),
    )

    # 验证文件存在
    for f in args.files:
        if not os.path.exists(f):
            logger.error(f"文件不存在: {f}")
            sys.exit(1)

    # 运行管线
    pipeline = Pipeline(config)
    report = pipeline.run(args.files)

    # 输出摘要
    print("\n" + "=" * 60)
    print("管线运行报告")
    print("=" * 60)
    print(f"  文件总数: {report.total_files}")
    print(f"  成功: {report.success_count}")
    print(f"  失败: {report.error_count}")
    print(f"  Neo4j 导出: {'是' if report.neo4j_exported else '否'}")
    print(f"  输出目录: {config.output_dir}")
    print(f"  报告文件: {os.path.join(config.output_dir, 'pipeline_report.json')}")
    print("=" * 60)

    if report.error_count > 0:
        for a in report.artifacts:
            if a.errors:
                print(f"\n错误详情 ({a.source_file}):")
                for e in a.errors:
                    print(f"  - {e}")

    sys.exit(0 if report.error_count == 0 else 1)


if __name__ == "__main__":
    main()


