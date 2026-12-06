# 图2：三层知识图谱重绘说明

## 文件

- 中文主版：Fig2_KG_three_layers_source.svg、Fig2_KG_three_layers.pdf、Fig2_KG_three_layers_preview.png。
- 对应英文版：Fig2_KG_three_layers_source_en.svg、Fig2_KG_three_layers_en.pdf、Fig2_KG_three_layers_preview_en.png。

SVG宽180 mm，高167.625 mm；三个独立展示面使用同一透视方向，正文、关系标签及公式保持水平。图谱主体、节点、分组边界、箭头、高亮框、底面及来源缩略图全部使用可编辑原生SVG元素。基座和圆柱销节点各嵌入一份高清透明图片，以SVG裁切区显示对应零件；图片数据为内嵌base64，不依赖外部文件。

## 内容依据与参考图分工

内容依据此前提供的第3.3节“面向装配规划的可追溯知识图谱构建”及本轮明确要求；本地Word正文用于旁证。优先使用本轮明确的领域、概念和关系含义，不补造继承结构或一致性规则。O=(C,R,ℋ,A)仅保留一次。

当前图用于保留三层空间构图；再制造拆解本体参考图用于借鉴领域分组、概念与属性组织和组间关系；汽车知识图谱参考图用于借鉴整体网络、选区放大及图文节点。参考图的领域术语、Is/Has/NextTo名称、节点数据、汽车图片及坐标轴均未移用。

图中关系使用论文语义的可读标签。未提供本体实现文件，因此这些标签不宣称是运行时schema标识符或已经通过程序端点校验。两个同类型概念的自关联弧线表示同类不同对象之间的装配/配合及特征配合关系，属于关系模式，不表示规划循环或继承。

## 三层组织

模式层为四个虚线领域：产品结构、工艺过程、资源、来源。圆角矩形表示概念，椭圆表示属性、类型或引用字段；虚线领域边界没有关系箭头。工具/工装、作业能力、工艺要求及CAD/文档/图像类型分支采用属性表达，没有自行增加独立本体类。跨域关系表达工艺作用对象、资源需求及跨源对象映射。

实例层左侧是10节点、11关系的整体说明性网络，右侧放大其中8个核心节点与9条关系。两幅视图由同一个数据对象生成，实体ID和关系ID完全一致。图文节点只嵌入在基座和圆柱销节点内，没有独立的大型零件展示或装配流程。

核心8节点为：销座组件、基座、圆柱销、孔特征、圆柱配合面、插入步骤、插入动作、孔轴对齐要求。整体网络的另2节点是导向工装和轴向引导能力，构成有意义的资源上下文，不是为增加密度加入的随机节点；这些资源同样属于说明性示例，不表达实验配置或必选工装。

下层并列展示基座CAD组件视图、工艺说明片段及装配图局部，资料使用CAD_01、DOC_01/§3和IMG_01/B作为短标识。CAD与装配图使用可编辑矢量几何绘制。工艺说明文字为：

> 将圆柱销插入基座孔，插入前保持孔轴对齐。

产品实例及资料统一注明为说明性示例，不是实际产品数据、实验图谱或Neo4j导出截图。零件图片复用此前生成的透明素材；本轮没有新增图像生成。

## 关联与删改

- 两条类型对应：零件概念→基座实例；设备概念→导向工装实例，使用浅灰虚线。
- 两条来源绑定：基座—特征关联→孔特征的关系标记，连接CAD孔区域；插入步骤—装配动作→插入动作的关系标记，连接工艺说明语句。
- 整体网络选区与放大子图只使用两条短连接线。
- 原右侧字段级追溯、证据节点、来源定位模块、相关公式和回绕箭头已删除。来源文件与区域标识只留在资料内部。

## 主要SVG分组

| ID | 内容 |
| --- | --- |
| three_planes | 三张统一方向的空间底面 |
| schema_panel / schema_domains | 上层本体与四领域分组 |
| schema_legend | 概念与属性/类型图例 |
| schema_relations | 独立于领域边界的有向语义关系 |
| product_cluster | 产品结构概念及标识属性 |
| process_cluster | 装配步骤、动作、要求、参数与取值 |
| resource_cluster | 设备、工具/工装和能力 |
| provenance_cluster | 来源、对象引用、类型、文件与定位字段 |
| instance_layer | 中层产品知识网络 |
| selected_region / selection_and_zoom | 选区轮廓及两条放大对应线 |
| overview_network | 10节点整体网络 |
| enlarged_subgraph / local_edges | 同数据集的8节点放大子图及关系标签 |
| local_base / local_pin | 嵌入对应图片的两个产品节点 |
| assertion_markers | 两条具体关系旁的断言标记 |
| provenance_layer | 下层三类资料 |
| source_cad / source_document / source_drawing | 可编辑资料示意和内容高亮 |
| type_correspondences | 两条类型对应线 |
| assertion_source_bindings | 两条具体断言的来源绑定线 |

## 字体、颜色与检查

英文使用Arial/Helvetica，中文使用Microsoft YaHei，O公式使用Cambria Math/Times New Roman。180 mm排版宽度下，层标题约9.6 pt，主要节点和关系标签约7.0 pt；资料内部短标识为次级文字。

产品结构：蓝色#DBEAF5，工艺：青绿#DCF0E9，资源：橙色#F5E7D3，来源：紫灰#EAE6EF。关系线#54748B，类型线#92A6B5，来源绑定#927DA0。底面均为浅色，不以颜色表示置信度或真实性。

检查包括：双视图实体和关系集合一致；核心子图没有新增或重复实体；两条类型线、两条来源线、两条短放大线数量正确；所有文字为水平text；图片内嵌且无外部路径；中文说明原句完整；SVG标识唯一；中英文文字重叠检查；PDF单页与字体资源；最终PDF以600 dpi生成预览并检查图片裁切、节点、关系和资料高亮。

## 图注

**图2 面向装配规划的知识模式与三层知识图谱结构。** 上层按产品结构、工艺过程、资源和来源领域组织装配知识模式；中层展示说明性产品知识网络及其代表性放大子图；下层展示相应CAD、工艺说明和装配图资料。虚线表示代表性类型对应，关系旁的断言标记及来源线表示具体知识与工程资料之间的关联。产品实例与资料均为说明性示例。

**Fig. 2. Knowledge schema and three-layer knowledge graph for assembly planning.** The upper plane organizes the knowledge schema into product structure, process semantics, resources and provenance. The middle plane presents an illustrative product network and an enlarged representative subgraph derived from the same data. The lower plane shows corresponding CAD, instruction and assembly-drawing sources. Dashed links denote representative type correspondence, while assertion markers and source links associate specific relations with engineering source content. Product instances and source materials are illustrative examples.
