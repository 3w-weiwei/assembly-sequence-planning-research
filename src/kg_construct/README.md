# 知识图谱构建管线 (KG Construct)

从多源异构文件（PDF 工艺文档、图片、STEP CAD 模型）中自动构建装配工艺知识图谱，输出到 Neo4j 图数据库或本地 JSON 文件。

## 架构概览

```
多源文件                                Neo4j 知识图谱
  │                                         ▲
  ├─ PDF 文档 ──→ PDFExtractor              │
  │    │  文本块 + 图片                      │
  │    ├──→ LLMExtractor (实体抽取)          │
  │    └──→ ImageExtractor (图片分类/描述)    │
  │              │                          │
  ├─ 图片文件 ────┘                          │
  │                                         │
  ├─ STEP 模型 ──→ STEPExtractor             │
  │    │  组件 + 几何信息                    │
  │    │                                    │
  │    └──→ WorkflowBuilder ──→ Neo4jExporter
  │           工作流步骤          可溯源三元组
  │           可溯源三元组
  │
  └──→ 本地 JSON 输出 (Neo4j 不可用时的降级方案)
```

## 管线阶段

| 阶段 | 组件 | 输入 | 输出 |
|------|------|------|------|
| 1. PDF 处理 | `PDFExtractor` | `.pdf` 文件 | 文本块 + 内嵌图片 |
| 2. 图片处理 | `ImageExtractor` | `.jpg/.png` 等图片 | 类别 + 结构化描述 |
| 3. STEP 处理 | `STEPExtractor` | `.step/.stp` 文件 | 组件几何 + 约束 |
| 4. LLM 抽取 | `LLMExtractor` | 文本块 | 固定字段实体 + 开放知识关系 |
| 5. 工作流构建 | `WorkflowBuilder` | 抽取实体 | 工作流步骤 + 可溯源三元组 + 开放知识 |
| 6. Neo4j 导出 | `Neo4jExporter` | 管线产物 | Neo4j 图数据库 |

## 快速开始

### 安装依赖

```bash
# 核心依赖
pip install PyMuPDF Pillow langchain-text-splitters langchain-neo4j langchain-ollama langextract

# 可选: STEP 文件处理
pip install pythonocc-core

# 可选: Neo4j
# 需要运行 Neo4j 数据库实例
```

### 基本用法

```bash
# 处理单个 PDF
python -m kg_construct example.pdf

# 处理多个文件
python -m kg_construct assembly.pdf product.jpg model.stp

# 指定输出目录
python -m kg_construct --output ./output file.pdf

# 启用 Neo4j 导出
python -m kg_construct --neo4j file.pdf

# 只保留固定本体字段，不抽取开放知识
python -m kg_construct --no-open-knowledge file.pdf
```

### Python API

```python
from kg_construct import Pipeline, PipelineConfig, Neo4jConfig
from kg_construct.config import LLMConfig

# 自定义配置
config = PipelineConfig(
    output_dir="./my_output",
    export_to_neo4j=True,
    neo4j=Neo4jConfig(
        uri="bolt://localhost:7687",
        username="neo4j",
        password="<set-your-password>",
        database="neo4j",
    ),
    llm=LLMConfig(
        ollama_model="qwen3:8b",
        ollama_vl_model="qwen3-vl:8b",
        ollama_base_url="http://localhost:11434",
    ),
)

pipeline = Pipeline(config)
report = pipeline.run([
    "docs/assembly_process.pdf",
    "docs/explosion_view.jpg",
    "models/product.stp",
])

print(f"成功: {report.success_count}/{report.total_files}")
print(f"输出: {config.output_dir}")
```

## 配置

所有配置通过 `PipelineConfig` 统一管理，支持环境变量覆盖：

| 环境变量 | 说明 | 默认值 |
|----------|------|--------|
| `KG_NEO4J_URI` | Neo4j 连接地址 | `bolt://localhost:7687` |
| `KG_NEO4J_USERNAME` | Neo4j 用户名 | `neo4j` |
| `KG_NEO4J_PASSWORD` | Neo4j 密码 | 无（必须通过环境变量或命令行提供） |
| `KG_NEO4J_DATABASE` | Neo4j 数据库名 | `test` |
| `KG_OLLAMA_MODEL` | 文本抽取模型 | `qwen3:8b` |
| `KG_OLLAMA_VL_MODEL` | 视觉模型 | `qwen3-vl:8b` |
| `KG_OLLAMA_BASE_URL` | Ollama 地址 | `http://localhost:11434` |
| `KG_EXPORT_TO_NEO4J` | 是否导出 Neo4j | `false` |
| `KG_ENABLE_OPEN_KNOWLEDGE` | 是否保留固定本体之外的开放知识关系 | `true` |
| `KG_OPEN_RELATION_TYPE` | 开放知识在 Neo4j 中使用的统一技术关系类型 | `RELATED_TO` |
| `KG_MIN_OPEN_CONFIDENCE` | 开放知识最低置信度阈值 | `0.45` |
| `KG_DEBUG` | 调试模式 | `false` |

### 选择性启用阶段

```python
config = PipelineConfig(
    enable_pdf=True,
    enable_image=False,     # 跳过图片处理
    enable_step=False,      # 跳过 STEP 处理
    enable_llm_extraction=True,
    enable_neo4j_export=False,
)
```

## 知识图谱结构

当前实现与论文第 3.2 节对齐，图谱逻辑上分为三层：

- **模式层**：`OntologyClass`、`OntologyRelation`，由 `ontology.py` 中的 `O=(C,R,H,A)` 写入 Neo4j。
- **实例层**：`Step`、`Action`、`Equipment`、`Workstation`、`Product`、`Assembly`、`Part`、`Face`、`JointType`、`Material` 等可查询实体。
- **多模态源层**：`Doc`、`Chunk`、`Image`、`ImageExtract`、`StepFile`、`StepComponent`，作为来源算子 `sigma` 的回链锚点。
- **开放知识层**：`OpenEntity`、`OpenClaim` 和统一 `RELATED_TO` 关系，用于保留固定本体之外但有证据支撑的事实、约束、属性、影响和注意事项。开放知识不分配具体语义 label，语义短语保存在 `predicate_text`，证据保存在 `evidence_text`。

### 节点类型

| 标签 | 说明 | 唯一键 |
|------|------|--------|
| `Doc` | 工艺文档源节点 | `doc_id` |
| `Chunk` | 文档文本块，保留页码和字符偏移 | `chunk_id` |
| `Image` | 图像源节点，保留语义类别 | `image_id` |
| `ImageExtract` | VLM 图像结构化理解结果 | `extract_id` |
| `StepFile` | STEP 文件源节点 | `file_path` |
| `StepComponent` | STEP 几何组件源节点 | `component_id` |
| `Step` | 工艺步骤 | `step_id` |
| `Action` | 工艺动作/原语 | `name` |
| `Equipment` | 设备、工具或工装 | `name` |
| `Workstation` | 工位/位置 | `name` |
| `Product` | 产品 | `name` |
| `Assembly` | 装配体/子装配体 | `name` |
| `Part` | 零件，内联 bbox、重心和拓扑统计 | `part_id` |
| `Face` | 几何面 | `face_id` |
| `JointType` | 连接类型 | `name` |
| `Parameter` | 图纸/工艺中的数值参数、公差、粗糙度、检测阈值等 | `parameter_id` |
| `MatingFeature` | 孔、轴、槽、凸台、螺纹、配合面等具体配合特征 | `feature_id` |
| `Material` | 物料/辅料 | `name` |

### 关系类型

```cypher
// 产品结构与几何
(Product)-[:HAS_ASSEMBLY]->(Assembly)
(Assembly)-[:HAS_COMPONENT]->(Assembly|Part)
(Part)-[:HAS_FACE]->(Face)
(Part)-[:HAS_MATING]->(Part)
(Part)-[:JOINED_BY]->(JointType)
(Part)-[:MAPS_TO]->(StepComponent)
(Part|Step|Assembly)-[:HAS_PARAMETER {param_context}]->(Parameter)
(Part)-[:HAS_MATING_FEATURE]->(MatingFeature)
(MatingFeature)-[:FEATURE_MATES_WITH {fit_type, fit_code, confidence}]->(MatingFeature)

// 工艺过程
(Doc)-[:HAS_STEP]->(Step)
(Step)-[:HAS_SUBSTEP]->(Step)
(Step)-[:PRECEDES {constraint_type}]->(Step)
(Step)-[:OPERATES_ON {role}]->(Part)
(Step)-[:REQUIRES_PREPROCESS]->(Step)
(Step)-[:HAS_ACTION]->(Action)
(Step)-[:USES_TOOL]->(Equipment)
(Step)-[:REQUIRES_FIXTURE]->(Equipment)
(Step)-[:USES_MATERIAL]->(Material)
(Step)-[:LOCATED_AT]->(Workstation)
(Step)-[:HAS_ORIENTATION {orientation}]->(Part|Assembly)
(Step)-[:HAS_ASSEMBLY_DIRECTION {direction, confidence}]->(Part|Assembly)

// 溯源层
(Doc|StepFile)-[:CONTAINS]->(Chunk|Image|StepComponent)
(Chunk)-[:HAS_IMAGE]->(Image)
(ImageExtract)-[:EXTRACTED_FROM]->(Image)
(instance)-[:FROM_SOURCE {extraction_method, confidence}]->(Chunk|Image|StepComponent)

// 开放知识
(OpenEntity)-[:RELATED_TO {
  relation_id,
  predicate_text,
  evidence_text,
  confidence,
  sigma_source_id,
  sigma_locator
}]->(OpenEntity)
(OpenEntity)-[:HAS_OPEN_CLAIM]->(OpenClaim)-[:CLAIM_TARGET]->(OpenEntity)
(OpenClaim)-[:FROM_SOURCE]->(Chunk|Image|StepComponent)
```

每条 `TraceableTriple` 均保存 `sigma_source_type`、`sigma_source_id`、`sigma_locator` 等关系属性；Neo4j 导出时还会建立 `FROM_SOURCE` 回链。
每条开放知识关系同样保存来源、证据和置信度，但不进入强本体关系校验；校验只检查头尾实体、关系短语、证据文本、来源和置信度。
## 输出文件

每次运行在输出目录中为每个输入文件创建子目录：

```
kg_output/
├── pipeline_report.json        # 管线运行报告
├── assembly_process/           # 每个文件的产物
│   ├── workflow.json           # 工作流步骤
│   ├── triples.jsonl           # 可溯源三元组
│   ├── open_knowledge.jsonl    # 固定本体之外的开放知识关系
│   ├── images.json             # 图片处理结果
│   └── step_model.json         # STEP 模型提取结果
└── images/                     # 从 PDF 提取的图片
```

## 自定义扩展

### 添加分类规则

```python
from kg_construct.processors.workflow_builder import WorkflowBuilder

builder = WorkflowBuilder()
# 添加自定义动作分类
builder._DEFAULT_ACTION_RULES.append(
    ("铆接", "铆接", "铆接", "装配")
)
```

### 自定义实体抽取类别

```python
from kg_construct.config import ExtractionConfig

config = ExtractionConfig(
    extraction_classes=[
        "step_no", "step_title",
        "material_or_part", "equipment_or_agent",
        "action_or_process", "parameter_or_datapoint",
        "quality_check",        # 新增
    ],
)
```

### 自定义图片类别模板

修改 `kg_construct/extractors/image_extractor.py` 中的 `IMAGE_CATEGORY_TEMPLATES` 字典，添加新的图片类别和对应的 LMM 提示词模板。

### 图纸类型路由

图片处理现在支持图纸专用路由，VLM 会先分类再使用专用 JSON 模板：

- `part_drawing`：零件工程图，抽取 `Part`、`Parameter`、`MatingFeature`。
- `assembly_drawing`：装配工程图，抽取 BOM、`HAS_COMPONENT`、`HAS_MATING`、配合信息。
- `section_view`：剖视图，抽取内部配合面和剖视可见关系。
- `exploded_view`：装配爆炸图，抽取装配层次和 `HAS_ASSEMBLY_DIRECTION`。
- `process_flow`：工艺流程图，抽取 `Step`、`PRECEDES`、`Workstation`。
- `fixture_drawing`：工装夹具图，抽取 `Equipment` 和 `REQUIRES_FIXTURE`。
- `layout_diagram`：产线布局图，抽取工位、设备和开放物流关系。
- `3d_model_screenshot`：三维模型截图，作为视觉证据保留。

当 VLM 返回 `fixed_kg` / `open_kg` 结构时，`DrawingKGBuilder` 会将其转换为严格三元组和开放知识；否则图片仍按普通 `ImageExtract` 保存。

