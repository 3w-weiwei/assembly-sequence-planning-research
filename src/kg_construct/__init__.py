"""Assembly-process knowledge graph construction package."""

from .config import PipelineConfig, Neo4jConfig, LLMConfig, PDFConfig, ImageConfig, STEPConfig, ExtractionConfig, default_config
from .models import (
    PipelineArtifact,
    PipelineReport,
    PDFResult,
    ImageResult,
    STEPResult,
    ExtractionResult,
    ExtractedEntity,
    OpenKnowledgeRelation,
    WorkflowStep,
    TraceableTriple,
    SourceRef,
)
from .ontology import AssemblyOntology, default_ontology

__all__ = [
    "Pipeline",
    "PipelineConfig",
    "Neo4jConfig",
    "LLMConfig",
    "PDFConfig",
    "ImageConfig",
    "STEPConfig",
    "ExtractionConfig",
    "default_config",
    "PipelineArtifact",
    "PipelineReport",
    "PDFResult",
    "ImageResult",
    "STEPResult",
    "ExtractionResult",
    "ExtractedEntity",
    "OpenKnowledgeRelation",
    "WorkflowStep",
    "TraceableTriple",
    "SourceRef",
    "AssemblyOntology",
    "default_ontology",
    "DrawingKGBuilder",
]


def __getattr__(name):
    if name == "Pipeline":
        from .pipeline import Pipeline

        return Pipeline
    if name == "DrawingKGBuilder":
        from .processors import DrawingKGBuilder

        return DrawingKGBuilder
    raise AttributeError(name)
