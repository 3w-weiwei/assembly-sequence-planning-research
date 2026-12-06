"""Image extractor using OpenAI-compatible VLM or local Ollama fallback."""

from __future__ import annotations

import base64
import json
import logging
import os
import re
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, Optional

try:
    from PIL import Image, ImageOps
except ImportError as exc:
    raise ImportError("请安装 Pillow: pip install pillow") from exc

from ..config import ImageConfig, LLMConfig
from ..models import ImageResult, SourceRef
from ..ontology import AssemblyOntology, default_ontology

logger = logging.getLogger(__name__)

DRAWING_ALLOWED_RELATIONS: Dict[str, list[str]] = {
    "part_drawing": [
        "HAS_PARAMETER",
        "HAS_MATING_FEATURE",
        "FEATURE_MATES_WITH",
        "FROM_SOURCE",
    ],
    "assembly_drawing": [
        "HAS_COMPONENT",
        "HAS_MATING",
        "JOINED_BY",
        "HAS_PARAMETER",
        "HAS_MATING_FEATURE",
        "FEATURE_MATES_WITH",
        "PRECEDES",
        "FROM_SOURCE",
    ],
    "section_view": [
        "HAS_MATING",
        "HAS_MATING_FEATURE",
        "FEATURE_MATES_WITH",
        "HAS_PARAMETER",
        "FROM_SOURCE",
    ],
    "exploded_view": [
        "HAS_COMPONENT",
        "HAS_MATING",
        "HAS_ASSEMBLY_DIRECTION",
        "PRECEDES",
        "FROM_SOURCE",
    ],
    "process_flow": [
        "HAS_STEP",
        "PRECEDES",
        "HAS_ACTION",
        "USES_TOOL",
        "LOCATED_AT",
        "FROM_SOURCE",
    ],
    "fixture_drawing": [
        "REQUIRES_FIXTURE",
        "USES_TOOL",
        "HAS_PARAMETER",
        "FROM_SOURCE",
    ],
    "layout_diagram": [
        "LOCATED_AT",
        "USES_TOOL",
        "PRECEDES",
        "FROM_SOURCE",
    ],
    "equipment_diagram": [
        "USES_TOOL",
        "REQUIRES_FIXTURE",
        "HAS_PARAMETER",
        "FROM_SOURCE",
    ],
    "equipment_photo": [
        "USES_TOOL",
        "REQUIRES_FIXTURE",
        "FROM_SOURCE",
    ],
    "3d_model_screenshot": [
        "HAS_COMPONENT",
        "HAS_MATING",
        "HAS_MATING_FEATURE",
        "FROM_SOURCE",
    ],
}

IMAGE_CATEGORY_TEMPLATES: Dict[str, Dict[str, str]] = {
    "part_drawing": {
        "name": "零件工程图",
        "description": "含多视图、尺寸、公差、粗糙度、标题栏和材料信息的零件图。",
        "template": """你是零件工程图知识抽取器。只读取图像中清晰可见的标注，不要猜测。请只返回 JSON：
{
  "drawing_type": "part_drawing",
  "description": "图纸整体描述",
  "fixed_kg": {
    "entities": [
      {"type": "Part", "name": "零件名称", "part_id": "图号或零件编号", "material": "材料", "source_span": "标题栏原文"}
    ],
    "mating_features": [
      {
        "name": "特征名称或标注",
        "belongs_to_part": "零件名称或编号",
        "feature_type": "hole/shaft/slot/boss/thread/surface/unknown",
        "nominal_size": "公称尺寸，含单位",
        "tolerance": "公差或配合代号",
        "surface_finish": "表面粗糙度",
        "source_span": "图中可见标注原文"
      }
    ],
    "parameters": [
      {
        "belongs_to_type": "Part",
        "belongs_to": "零件名称或编号",
        "name": "参数名称",
        "value": "数值或完整标注",
        "unit": "单位",
        "param_type": "dimensional/geometric/surface/thermal/mechanical/electrical/unknown",
        "applies_to": "适用部位",
        "source_span": "图中可见标注原文"
      }
    ],
    "triples": []
  },
  "open_kg": {
    "triples": [
      {
        "head": {"type": "Part", "name": "实体名"},
        "relation": "RELATED_TO",
        "tail": {"type": "OpenEntity", "name": "要求或说明"},
        "attrs": {
          "predicate_text": "图中可见关系短语",
          "evidence_text": "图中原始标注或技术要求文字",
          "confidence": 0.8,
          "info_level": "L3",
          "modality": "image",
          "relation_category": "constraint/property/unclassified"
        }
      }
    ]
  },
  "uncertain": ["模糊或无法确认的标注"]
}""",
    },
    "assembly_drawing": {
        "name": "装配工程图",
        "description": "含多零件组合视图、BOM、气泡序号、配合公差或技术要求的装配图。",
        "template": """你是装配工程图知识抽取器。请重点读取 BOM、装配关系、配合标注和技术要求；不确定方向时设置 direction_certain=false。只返回 JSON：
{
  "drawing_type": "assembly_drawing",
  "description": "图纸整体描述",
  "fixed_kg": {
    "entities": [
      {"type": "Assembly", "name": "装配体名称", "assembly_id": "图号或装配编号", "source_span": "标题栏原文"},
      {"type": "Part", "name": "零件名称", "part_id": "零件编号", "material": "材料", "quantity": "数量", "source_span": "BOM行原文"}
    ],
    "parameters": [],
    "mating_features": [],
    "triples": [
      {
        "head": {"type": "Assembly/Part", "name": "头实体"},
        "relation": "HAS_COMPONENT/HAS_MATING/JOINED_BY/FEATURE_MATES_WITH/PRECEDES",
        "tail": {"type": "Part/Assembly/JointType/MatingFeature/Step", "name": "尾实体"},
        "attrs": {"fit_type": "clearance/interference/transition/unknown", "fit_code": "H7/h6等", "direction_certain": true, "confidence": "high/medium/low"},
        "source_span": "图中可见证据"
      }
    ]
  },
  "open_kg": {"triples": []},
  "uncertain": ["无法确认的信息"]
}""",
    },
    "section_view": {
        "name": "剖视图",
        "description": "展示内部结构、配合面、截面和隐藏装配关系的工程图视图。",
        "template": """请分析这张机械剖视图，并只返回 JSON：
{
  "drawing_type": "section_view",
  "description": "剖视图描述",
  "fixed_kg": {
    "entities": [],
    "mating_features": [
      {"name": "剖视可见配合面或特征", "belongs_to_part": "所属零件", "feature_type": "surface/hole/shaft/thread/unknown", "nominal_size": "", "tolerance": "", "surface_finish": "", "source_span": "可见标注"}
    ],
    "parameters": [],
    "triples": [
      {"head": {"type": "Part", "name": "基座件"}, "relation": "HAS_MATING", "tail": {"type": "Part", "name": "移动件"}, "attrs": {"direction_certain": false, "confidence": "medium"}, "source_span": "剖视图中的可见配合证据"}
    ]
  },
  "open_kg": {"triples": []},
  "uncertain": []
}""",
    },
    "exploded_view": {
        "name": "装配爆炸图",
        "description": "表达多个零部件空间分解、相对位置和装配方向的爆炸图。",
        "template": """请分析这张装配爆炸图，并只返回 JSON：
{
  "drawing_type": "exploded_view",
  "description": "产品整体描述",
  "fixed_kg": {
    "entities": [{"type": "Part", "name": "可见零件名", "part_id": "标注编号", "source_span": "标注原文"}],
    "triples": [
      {"head": {"type": "Assembly", "name": "装配体"}, "relation": "HAS_COMPONENT", "tail": {"type": "Part", "name": "零件"}, "attrs": {"confidence": "medium"}, "source_span": "爆炸图标注"},
      {"head": {"type": "Step", "name": "装配动作或步骤"}, "relation": "HAS_ASSEMBLY_DIRECTION", "tail": {"type": "Part", "name": "零件"}, "attrs": {"direction": "箭头或接近方向", "confidence": "medium"}, "source_span": "箭头或空间分离证据"}
    ]
  },
  "open_kg": {"triples": []},
  "uncertain": []
}""",
    },
    "process_flow": {
        "name": "工艺流程图",
        "description": "含流程箭头、工序方框、判断节点和工位标注的流程图。",
        "template": """请分析这张工艺流程图，并只返回 JSON：
{
  "drawing_type": "process_flow",
  "description": "流程描述",
  "fixed_kg": {
    "entities": [{"type": "Step", "name": "工序名", "step_no": 1, "source_span": "流程框文字"}],
    "triples": [
      {"head": {"type": "Step", "name": "前序工序"}, "relation": "PRECEDES", "tail": {"type": "Step", "name": "后序工序"}, "attrs": {"confidence": "high"}, "source_span": "箭头证据"},
      {"head": {"type": "Step", "name": "工序名"}, "relation": "LOCATED_AT", "tail": {"type": "Workstation", "name": "工位名"}, "attrs": {}, "source_span": "工位标注"}
    ]
  },
  "open_kg": {"triples": []},
  "uncertain": []
}""",
    },
    "fixture_drawing": {
        "name": "工装夹具图",
        "description": "含夹具结构、定位销、夹紧机构、零件安装位置的图纸。",
        "template": """请分析这张工装夹具图，并只返回 JSON：
{
  "drawing_type": "fixture_drawing",
  "description": "夹具图描述",
  "fixed_kg": {
    "entities": [{"type": "Equipment", "name": "夹具或机构名称", "equipment_type": "fixture", "source_span": "图中标注"}],
    "parameters": [
      {"belongs_to_type": "Equipment", "belongs_to": "夹具名称", "name": "夹紧力/行程/定位精度", "value": "数值", "unit": "单位", "param_type": "mechanical", "applies_to": "适用部位", "source_span": "标注原文"}
    ],
    "triples": [
      {"head": {"type": "Step", "name": "相关工序"}, "relation": "REQUIRES_FIXTURE", "tail": {"type": "Equipment", "name": "夹具名称"}, "attrs": {"confidence": "medium"}, "source_span": "夹具用途证据"}
    ]
  },
  "open_kg": {"triples": []},
  "uncertain": []
}""",
    },
    "layout_diagram": {
        "name": "产线布局图",
        "description": "含工位平面布局、物流路径、设备位置和输送方向的图。",
        "template": """请分析这张产线布局图，并只返回 JSON：
{
  "drawing_type": "layout_diagram",
  "description": "布局描述",
  "fixed_kg": {
    "entities": [
      {"type": "Workstation", "name": "工位名", "source_span": "图中标注"},
      {"type": "Equipment", "name": "设备名", "equipment_type": "conveyor/robot/fixture/tool/unknown", "source_span": "图中标注"}
    ],
    "triples": []
  },
  "open_kg": {
    "triples": [
      {"head": {"type": "Workstation", "name": "起点工位"}, "relation": "RELATED_TO", "tail": {"type": "Workstation", "name": "终点工位"}, "attrs": {"predicate_text": "物流路径或输送方向", "evidence_text": "图中箭头/标注", "confidence": 0.75, "info_level": "L3", "modality": "image", "relation_category": "co_occurrence"}}
    ]
  },
  "uncertain": []
}""",
    },
    "3d_model_screenshot": {
        "name": "三维模型截图",
        "description": "三维渲染、模型截图、装配步骤截图，用作视觉证据。",
        "template": """请分析这张三维模型截图，并只返回 JSON：
{
  "drawing_type": "3d_model_screenshot",
  "description": "可见几何和装配状态描述",
  "visual_evidence_only": true,
  "visible_parts": ["可见零件"],
  "visible_features": ["可见孔、槽、配合面等"],
  "open_kg": {"triples": []},
  "uncertain": ["无法仅凭截图确认的信息"]
}""",
    },
    "flow_chart": {
        "name": "装配工艺流程图",
        "description": "表达装配步骤、流程顺序、并行/条件关系的流程图。",
        "template": """请分析这张装配工艺流程图，并只返回 JSON：
{
  "description": "整体流程描述",
  "steps": ["步骤1", "步骤2"],
  "relationships": ["步骤关系"],
  "parameters": {"参数名": "参数值"},
  "quality_control": ["质量控制点"]
}""",
    },
    "part_3d_model": {
        "name": "零件三维模型图",
        "description": "单个零件或局部结构的三维模型图。",
        "template": """请分析这张零件三维模型图，并只返回 JSON：
{
  "description": "零件整体描述",
  "components": ["可见零件或区域"],
  "features": ["孔、槽、凸台、圆柱面等可见特征"],
  "interfaces": ["可见装配接口"],
  "uncertain": ["无法仅凭图像确认的信息"]
}""",
    },
    "explosion_view": {
        "name": "产品爆炸图",
        "description": "表达多个零部件空间分解、相对位置和装配方向的爆炸图。",
        "template": """请分析这张产品爆炸图，并只返回 JSON：
{
  "description": "产品整体描述",
  "components": ["部件1", "部件2"],
  "assembly_sequence": ["可见或标注支持的顺序"],
  "connections": ["连接或配合关系"],
  "approach_directions": ["装配接近方向"]
}""",
    },
    "equipment_photo": {
        "name": "机械设备实物图",
        "description": "工装、设备、机器人、夹具等实物照片。",
        "template": """请分析这张机械设备实物图，并只返回 JSON：
{
  "description": "设备整体描述",
  "main_functions": ["主要功能"],
  "key_components": {"部件": "功能"},
  "operation": ["可见操作或用途"],
  "uncertain": ["无法仅凭图像确认的信息"]
}""",
    },
    "equipment_diagram": {
        "name": "机械设备示意图",
        "description": "设备结构、工作原理或工装布局示意图。",
        "template": """请分析这张机械设备示意图，并只返回 JSON：
{
  "description": "设备或工装示意描述",
  "working_principle": "可见原理",
  "components": {"部件": "功能"},
  "specifications": {"参数": "图中标注值"},
  "uncertain": ["无法确认的信息"]
}""",
    },
    "unknown": {
        "name": "未知类型",
        "description": "无法归入预定义装配工艺图片类别。",
        "template": """请分析这张图片，并只返回 JSON：
{
  "description": "整体描述",
  "main_content": "主要内容",
  "key_features": ["关键可见特征"],
  "possible_usage": ["可能用途"],
  "uncertain": ["无法确认的信息"]
}""",
    },
}

VALID_CATEGORIES = list(IMAGE_CATEGORY_TEMPLATES.keys())

CATEGORY_ALIASES = {
    "flow_chart": "process_flow",
    "process_chart": "process_flow",
    "explosion_view": "exploded_view",
    "exploded": "exploded_view",
    "part_3d_model": "3d_model_screenshot",
    "assembly_3d_model": "3d_model_screenshot",
}

CLASSIFICATION_PROMPT = """你是机械装配工艺图片/图纸分类器。请根据图片内容从以下类别中选择且只选择一个：
- part_drawing：零件工程图，多视图、尺寸、公差、粗糙度、标题栏
- assembly_drawing：装配工程图，多零件组合、BOM、气泡序号、配合标注
- section_view：剖视图，内部结构、截面、配合面细节
- exploded_view：装配爆炸图，零件分离展示、爆炸方向箭头、空间层次
- process_flow：工艺流程图，流程箭头、工序方框、判断节点
- fixture_drawing：工装夹具图，定位销、夹紧机构、夹具结构
- layout_diagram：产线布局图，工位平面布局、物流路径、俯视图
- 3d_model_screenshot：三维模型截图或装配步骤截图
- equipment_photo：机械设备实物图
- equipment_diagram：机械设备示意图
- unknown：无法确定

只返回 JSON：{"category": "类别代码"}。
"""


class ImageExtractor:
    """Classify and describe assembly-process images."""

    def __init__(
        self,
        llm_config: Optional[LLMConfig] = None,
        image_config: Optional[ImageConfig] = None,
        ontology: Optional[AssemblyOntology] = None,
    ):
        self.llm_config = llm_config or LLMConfig()
        self.image_config = image_config or ImageConfig()
        self.ontology = ontology or default_ontology
        self._openai_client = None
        self._ollama_vl = None

    def _use_openai_compatible(self) -> bool:
        return bool(self.llm_config.api_key and self.llm_config.base_url and self.llm_config.model)

    def _get_openai_client(self):
        if self._openai_client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise ImportError("openai 未安装。使用远程视觉模型请先运行: pip install openai") from exc
            self._openai_client = OpenAI(
                api_key=self.llm_config.api_key,
                base_url=self.llm_config.base_url,
                timeout=60.0,
                max_retries=0,
            )
        return self._openai_client

    def _get_ollama_vl(self):
        if self._ollama_vl is None:
            try:
                from langchain_ollama import ChatOllama
            except ImportError as exc:
                raise ImportError("langchain-ollama 未安装。使用本地视觉模型请运行: pip install langchain-ollama") from exc
            self._ollama_vl = ChatOllama(model=self.llm_config.ollama_vl_model, base_url=self.llm_config.ollama_base_url, temperature=0)
        return self._ollama_vl

    def classify(self, image_path: str) -> str:
        img_data_url = self._image_to_data_url(image_path)
        raw = self._invoke_vlm(CLASSIFICATION_PROMPT, img_data_url, json_mode=True)
        payload = self._parse_json(raw)
        category = str(payload.get("category", "")).strip().lower()
        category = CATEGORY_ALIASES.get(category, category)
        if category in VALID_CATEGORIES:
            logger.info("Image classified: %s -> %s", image_path, category)
            return category
        for cat in VALID_CATEGORIES:
            if cat in raw.lower():
                return CATEGORY_ALIASES.get(cat, cat)
        logger.warning("Image category not recognized; use unknown: %s", image_path)
        return "unknown"

    def describe(self, image_path: str, category: str) -> Dict[str, Any]:
        template = IMAGE_CATEGORY_TEMPLATES.get(category, IMAGE_CATEGORY_TEMPLATES["unknown"])["template"]
        template = self._with_ontology_constraints(template, category)
        img_data_url = self._image_to_data_url(image_path)
        raw = self._invoke_vlm(template, img_data_url, json_mode=True)
        payload = self._parse_json(raw)
        if payload:
            return payload
        logger.warning("Image description JSON parse failed: %s", image_path)
        return {"raw": raw, "description": raw[:500]}

    def _with_ontology_constraints(self, template: str, category: str) -> str:
        allowed_relations = DRAWING_ALLOWED_RELATIONS.get(category, [])
        if not allowed_relations:
            allowed_relations = sorted(self.ontology.relation_domains)

        relation_lines = []
        for rel in allowed_relations:
            canonical = self.ontology.canonical_relation(rel)
            domain_range = self.ontology.relation_domains.get(canonical)
            if not domain_range:
                continue
            domain, range_ = domain_range
            relation_lines.append(f"- {canonical}: {'/'.join(domain)} -> {'/'.join(range_)}")

        concept_lines = []
        for label in sorted(self.ontology.concept_classes):
            if self.ontology.is_source_label(label):
                continue
            concept_lines.append(f"- {label}: unique_key={self.ontology.node_key(label)}")

        return "\n\n".join([
            template,
            "【当前本体约束】",
            "你必须把 fixed_kg 中的实体和关系限制在以下本体子模式内；不在列表中的关系不要放入 fixed_kg，应放入 open_kg。",
            "允许的概念类：",
            "\n".join(concept_lines),
            "当前图纸类型允许的 fixed_kg 关系及头尾类型：",
            "\n".join(relation_lines) if relation_lines else "- 无",
            "强制规则：",
            "- fixed_kg.triples[].relation 必须严格使用上方关系名。",
            "- fixed_kg.triples[].head.type 和 tail.type 必须满足该关系的头尾类型。",
            "- 不满足本体子模式、来源不清楚或只是备注说明的信息，写入 open_kg.triples。",
            "- open_kg 只使用 RELATED_TO、MENTIONS、SUPPORTED_BY、CO_OCCURS_WITH，真实语义写入 attrs.predicate_text。",
            "- 所有 source_span、evidence_text、参数值和标注值必须来自图像中可见文字或可见结构，不要补工程常识。",
        ])

    def process(self, image_path: str) -> ImageResult:
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"图片文件不存在: {image_path}")

        category = self.classify(image_path)
        content = self.describe(image_path, category)
        img_data_url = self._image_to_data_url(image_path)
        source = SourceRef(source_type="image", source_id=image_path, locator=image_path, metadata={"category": category})
        logger.info("Image processed: %s [%s]", image_path, category)
        return ImageResult(image_path=image_path, image_data_url=img_data_url, category=category, content=content, source=source)

    def _invoke_vlm(self, prompt: str, img_data_url: str, json_mode: bool = False) -> str:
        if self._use_openai_compatible():
            client = self._get_openai_client()
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": img_data_url, "detail": "high"}},
                    ],
                }
            ]
            # Prompt-level JSON is used because several compatible multimodal
            # models reject OpenAI's json_object response-format parameter.
            resp = client.chat.completions.create(
                model=self.llm_config.model,
                messages=messages,
                temperature=0,
                max_tokens=4096,
            )
            return resp.choices[0].message.content or "{}"

        from langchain_core.messages import HumanMessage

        llm = self._get_ollama_vl()
        msg = HumanMessage(content=[
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": img_data_url}},
        ])
        resp = llm.invoke([msg])
        return resp.content if hasattr(resp, "content") else str(resp)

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
        return {}

    def _image_to_data_url(self, image_path: str) -> str:
        p = Path(image_path)
        if not p.exists():
            raise FileNotFoundError(f"图片不存在: {p}")

        with Image.open(p) as img:
            try:
                img = ImageOps.exif_transpose(img)
            except Exception:
                pass
            if self.image_config.max_size:
                img.thumbnail(self.image_config.max_size)
            if img.mode in ("RGBA", "LA", "P", "CMYK", "YCbCr") or "A" in img.getbands():
                img = img.convert("RGB")
            buf = BytesIO()
            save_kwargs: Dict[str, Any] = {"quality": self.image_config.jpeg_quality, "optimize": True}
            if self.image_config.strip_exif:
                save_kwargs["exif"] = b""
            img.save(buf, format="JPEG", **save_kwargs)
        b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
        return f"data:image/jpeg;base64,{b64}"


def check_image_dependencies() -> bool:
    try:
        import openai  # noqa: F401
        return True
    except ImportError:
        try:
            import langchain_ollama  # noqa: F401
            return True
        except ImportError:
            logger.warning("Neither openai nor langchain-ollama is installed for image processing")
            return False
