"""
知识图谱构建管线 — 数据模型

定义管线中流转的所有数据结构，包括：
- 文档/文本块
- 图片信息
- STEP 模型提取结果
- LLM 抽取实体
- 工作流步骤
- 图三元组
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


# ============================================================
# 溯源引用（σ 算子）
# ============================================================

@dataclass
class SourceRef:
    """可溯源引用 — 即 σ 算子"""
    source_type: str          # "document_chunk" | "image" | "step_model" | "cypher_result"
    source_id: str            # 文档块 ID / 图片路径 / STEP 模型路径
    locator: str = ""         # 精确定位：页码+行号 / 图片区域 / 组件名
    text_excerpt: str = ""    # 原文摘录
    metadata: Dict[str, Any] = field(default_factory=dict)


# ============================================================
# PDF 处理产物
# ============================================================

@dataclass
class TextChunk:
    """文本块"""
    chunk_id: str
    text: str
    page: int = 0
    images: List[str] = field(default_factory=list)   # 关联的图片文件名
    source: Optional[SourceRef] = None


@dataclass
class PDFResult:
    """PDF 处理结果"""
    file_path: str
    file_name: str = ""
    num_pages: int = 0
    text: str = ""
    chunks: List[TextChunk] = field(default_factory=list)
    images: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


# ============================================================
# 图片处理产物
# ============================================================

@dataclass
class ImageResult:
    """单张图片处理结果"""
    image_path: str
    image_data_url: str = ""
    category: str = "unknown"          # flow_chart | part_3d_model | explosion_view | ...
    content: Dict[str, Any] = field(default_factory=dict)
    source: Optional[SourceRef] = None

    @property
    def image_id(self) -> str:
        return hashlib.md5(self.image_path.encode()).hexdigest()


# ============================================================
# STEP 模型提取产物
# ============================================================

@dataclass
class FaceGeometry:
    """STEP 几何面信息，对应论文中的 Face 概念类。"""
    face_index: int
    face_type: str = "freeform"          # planar | cylindrical | conical | spherical | toroidal | freeform
    area: float = 0.0
    normal_vector: List[float] = field(default_factory=list)
    location: List[float] = field(default_factory=list)
    radius: float = 0.0
    is_hole: bool = False
    axis_direction: List[float] = field(default_factory=list)
    axis_location: List[float] = field(default_factory=list)
    axis_range: List[float] = field(default_factory=list)


@dataclass
class AssemblyNode:
    """STEP 装配树中的装配体节点。"""
    name: str
    assembly_id: str
    entry: str = ""
    parent_id: str = ""
    parent_path: str = ""
    path: str = ""
    level: int = 0


@dataclass
class ComponentGeometry:
    """组件几何信息"""
    name: str
    entry: str = ""
    volume: float = 0.0
    surface_area: float = 0.0
    bbox: Optional[Dict[str, float]] = None       # {xmin, ymin, zmin, xmax, ymax, zmax, size_x, size_y, size_z}
    cog: Optional[Dict[str, float]] = None         # {x, y, z}
    topology: Optional[Dict[str, int]] = None       # {solids, shells, faces, edges, vertices}
    faces: List[FaceGeometry] = field(default_factory=list)
    features: List[str] = field(default_factory=list)
    geometry_hash: str = ""
    component_id: str = ""
    parent_assembly_id: str = ""
    parent_path: str = ""
    path: str = ""
    level: int = 0
    ref_entry: str = ""
    instance_entry: str = ""


@dataclass
class STEPResult:
    """STEP 模型提取结果"""
    file_path: str
    model_name: str = ""
    unit: str = "mm"
    component_count: int = 0
    components: List[ComponentGeometry] = field(default_factory=list)
    assemblies: List[AssemblyNode] = field(default_factory=list)
    constraints: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def model_id(self) -> str:
        return hashlib.md5(self.file_path.encode()).hexdigest()


# ============================================================
# LLM 实体抽取产物
# ============================================================

@dataclass
class ExtractedEntity:
    """LLM 抽取的单个实体"""
    extraction_class: str               # step_no | step_title | action_or_process | ...
    extraction_text: str                # 原文精确片段
    char_interval: Optional[Dict[str, int]] = None
    attributes: Dict[str, Any] = field(default_factory=dict)
    source: Optional[SourceRef] = None


@dataclass
class ExtractionResult:
    """单文档的 LLM 抽取结果"""
    text: str = ""
    extractions: List[ExtractedEntity] = field(default_factory=list)
    open_knowledge: List["OpenKnowledgeRelation"] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


# ============================================================
# 后处理 & 工作流
# ============================================================

@dataclass
class ActionItem:
    """工序动作"""
    text: str
    verb: str = ""
    action_category: str = ""
    phase: str = ""
    source: Optional[SourceRef] = None


@dataclass
class NamedItem:
    """具名实体（设备/物料/工位/参数/去向）"""
    text: str
    normalized_name: str = ""
    category: str = ""
    source: Optional[SourceRef] = None


@dataclass
class WorkflowStep:
    """单个工作流步骤"""
    step_no: int
    step_title: str = ""
    actions: List[ActionItem] = field(default_factory=list)
    equipments: List[NamedItem] = field(default_factory=list)
    materials: List[NamedItem] = field(default_factory=list)
    workstations: List[NamedItem] = field(default_factory=list)
    params: List[NamedItem] = field(default_factory=list)
    sinks: List[NamedItem] = field(default_factory=list)
    source: Optional[SourceRef] = None


# ============================================================
# 图三元组（可溯源）
# ============================================================

@dataclass
class TraceableTriple:
    """可溯源三元组 t̂ = (h, r, t, σ)"""
    head: str            # 头实体名
    relation: str        # 关系类型
    tail: str            # 尾实体名
    sigma: SourceRef     # 溯源引用
    head_label: str = ""   # 头实体 Neo4j 标签
    tail_label: str = ""   # 尾实体 Neo4j 标签
    confidence: float = 1.0
    properties: Dict[str, Any] = field(default_factory=dict)
    head_properties: Dict[str, Any] = field(default_factory=dict)
    tail_properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class OpenKnowledgeRelation:
    """开放知识关系。

    用于保留固定本体之外的有效知识。关系不分配具体语义 label，
    Neo4j 中统一使用技术关系类型，语义短语保存在 predicate_text。
    """
    head: str
    tail: str
    predicate_text: str
    evidence_text: str
    sigma: SourceRef
    confidence: float = 0.7
    head_type: str = "OpenEntity"
    tail_type: str = "OpenEntity"
    relation_type: str = "RELATED_TO"
    properties: Dict[str, Any] = field(default_factory=dict)
    relation_id: str = ""


# ============================================================
# 管线综合产物
# ============================================================

@dataclass
class PipelineArtifact:
    """管线处理完一个文件后的综合产物"""
    source_file: str
    pdf_result: Optional[PDFResult] = None
    image_results: List[ImageResult] = field(default_factory=list)
    step_result: Optional[STEPResult] = None
    extraction_result: Optional[ExtractionResult] = None
    workflow: List[WorkflowStep] = field(default_factory=list)
    triples: List[TraceableTriple] = field(default_factory=list)
    open_knowledge: List[OpenKnowledgeRelation] = field(default_factory=list)
    validation_report: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    doc_id: str = ""

    def __post_init__(self):
        if not self.doc_id and self.source_file:
            self.doc_id = hashlib.md5(self.source_file.encode()).hexdigest()


@dataclass
class PipelineReport:
    """管线运行报告"""
    artifacts: List[PipelineArtifact] = field(default_factory=list)
    total_files: int = 0
    success_count: int = 0
    error_count: int = 0
    neo4j_exported: bool = False
    validation_summary: Dict[str, Any] = field(default_factory=dict)
    started_at: str = ""
    finished_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_files": self.total_files,
            "success_count": self.success_count,
            "error_count": self.error_count,
            "neo4j_exported": self.neo4j_exported,
            "validation_summary": self.validation_summary,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "artifacts_summary": [
                {
                    "source_file": a.source_file,
                    "doc_id": a.doc_id,
                    "num_chunks": len(a.pdf_result.chunks) if a.pdf_result else 0,
                    "num_images": len(a.image_results),
                    "num_components": len(a.step_result.components) if a.step_result else 0,
                    "num_extractions": len(a.extraction_result.extractions) if a.extraction_result else 0,
                    "num_workflow_steps": len(a.workflow),
                    "num_triples": len(a.triples),
                    "num_open_knowledge": len(a.open_knowledge),
                    "validation_report": a.validation_report,
                    "errors": len(a.errors),
                }
                for a in self.artifacts
            ],
        }





