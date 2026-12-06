"""
知识图谱构建管线 — 统一配置

所有可配置项集中在本文档，支持：
- 环境变量覆盖（.env 文件）
- 代码内直接赋值
- CLI 参数覆盖（优先级最高）
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv


# ============================================================
# 路径工具
# ============================================================

def _load_project_env(package_dir: Optional[Path] = None) -> None:
    """Load local KG settings, falling back to the sibling harness config."""
    package_dir = Path(package_dir) if package_dir is not None else Path(__file__).resolve().parent
    explicit_env = os.environ.get("KG_CONSTRUCT_ENV_FILE", "").strip()
    candidates = (
        [Path(explicit_env)]
        if explicit_env
        else [package_dir / ".env", package_dir.parent / "harness" / ".env"]
    )
    for candidate in candidates:
        if candidate.is_file():
            load_dotenv(candidate, override=False)


_load_project_env()


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def _env_int(key: str, default: int) -> int:
    v = os.environ.get(key, "")
    return int(v) if v else default


def _env_float(key: str, default: float) -> float:
    v = os.environ.get(key, "")
    return float(v) if v else default


def _env_bool(key: str, default: bool) -> bool:
    v = os.environ.get(key, "").lower()
    if v in ("1", "true", "yes"):
        return True
    if v in ("0", "false", "no"):
        return False
    return default


# ============================================================
# 配置数据类
# ============================================================

@dataclass
class Neo4jConfig:
    """Neo4j 图数据库连接配置"""
    uri: str = _env("KG_NEO4J_URI", "bolt://localhost:7687")
    username: str = _env("KG_NEO4J_USERNAME", "neo4j")
    password: str = _env("KG_NEO4J_PASSWORD", "")
    database: str = _env("KG_NEO4J_DATABASE", "test")
    query_timeout: int = _env_int("KG_NEO4J_QUERY_TIMEOUT", 60)


@dataclass
class LLMConfig:
    """LLM/VLM configuration.

    If api_key + base_url + model are set, the pipeline uses the
    OpenAI-compatible Chat Completions API. Otherwise it falls back to
    local Ollama settings.
    """
    api_key: str = _env("KG_LLM_API_KEY", "")
    base_url: str = _env("KG_LLM_BASE_URL", "https://llm-83sh77n0flne251d.cn-beijing.maas.aliyuncs.com/compatible-mode/v1")
    model: str = _env("KG_LLM_MODEL", "qwen3.6-flash")
    ollama_model: str = _env("KG_OLLAMA_MODEL", "qwen3:8b")
    ollama_base_url: str = _env("KG_OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_vl_model: str = _env("KG_OLLAMA_VL_MODEL", "qwen3-vl:8b")


@dataclass
class PDFConfig:
    """PDF 处理配置"""
    chunk_size: int = 1200
    chunk_overlap: int = 200
    extract_images: bool = True
    extract_tables: bool = False
    preserve_layout: bool = True
    min_image_size: int = 100          # 最小图片尺寸（小于此值忽略）
    image_format: str = "png"
    ocr_enabled: bool = False
    # 自定义分隔符优先级（从大到小）
    separators: List[str] = field(default_factory=lambda: [
        "\n工序", "工序", "\n", "。", "！", "？"
    ])


@dataclass
class ImageConfig:
    """图片处理配置"""
    max_size: tuple = (2048, 2048)     # 上传到 LMM 前等比缩放最大尺寸
    jpeg_quality: int = 90
    strip_exif: bool = True


@dataclass
class STEPConfig:
    """STEP 模型处理配置"""
    extract_geometry: bool = True
    extract_topology: bool = True
    extract_constraints: bool = True
    geometry_tolerance: float = 1e-6


@dataclass
class ExtractionConfig:
    """LLM 实体抽取配置"""
    # 抽取提示词中的自定义类别名映射（可扩展）
    extraction_classes: List[str] = field(default_factory=lambda: [
        "step_no",
        "step_title",
        "material_or_part",
        "equipment_or_agent",
        "workstation_or_position",
        "action_or_process",
        "parameter_or_datapoint",
        "data_sink",
    ])
    # 动作分类规则（键 → (类别, 归一化名, 阶段)）
    action_rules: List[dict] = field(default_factory=list)
    # 设备分类规则
    equipment_rules: List[dict] = field(default_factory=list)
    # 物料分类规则
    material_rules: List[dict] = field(default_factory=list)
    # 工位分类规则
    workstation_rules: List[dict] = field(default_factory=list)
    # 参数分类规则
    parameter_rules: List[dict] = field(default_factory=list)
    # 数据去向分类规则
    sink_rules: List[dict] = field(default_factory=list)
    # 是否抽取固定本体之外的开放知识关系
    enable_open_knowledge: bool = _env_bool("KG_ENABLE_OPEN_KNOWLEDGE", True)
    # 开放知识在图数据库中的统一技术关系类型
    open_relation_type: str = _env("KG_OPEN_RELATION_TYPE", "RELATED_TO")
    # 开放知识最低置信度阈值
    min_open_confidence: float = _env_float("KG_MIN_OPEN_CONFIDENCE", 0.45)


@dataclass
class PipelineConfig:
    """主配置 — 聚合所有子配置"""
    neo4j: Neo4jConfig = field(default_factory=Neo4jConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    pdf: PDFConfig = field(default_factory=PDFConfig)
    image: ImageConfig = field(default_factory=ImageConfig)
    step: STEPConfig = field(default_factory=STEPConfig)
    extraction: ExtractionConfig = field(default_factory=ExtractionConfig)

    # 输出目录
    output_dir: str = "./kg_output"

    # 是否导出到 Neo4j（若 Neo4j 不可用会自动降级为仅文件输出）
    export_to_neo4j: bool = _env_bool("KG_EXPORT_TO_NEO4J", False)

    # 启用哪些阶段
    enable_pdf: bool = True
    enable_image: bool = True
    enable_step: bool = True
    enable_llm_extraction: bool = True
    enable_neo4j_export: bool = True

    # 全局调试开关
    debug: bool = _env_bool("KG_DEBUG", False)


# 全局单例
default_config = PipelineConfig()


