# 可追溯知识图谱与多智能体证据闭环装配序列规划

这是未投稿论文的研究材料与写作交接仓库。用 STEP、图纸与工艺资料构建可追溯知识图谱，再由主智能体组织证据获取、候选装配序列与条件式几何反馈。机用虎钳和锂电池模组分别检验不同输入条件下的证据和步骤语义表达。

## 接手入口

1. 打开 [2026-11-03 批注与修订稿](manuscript/current/2026-11-03-annotated.docx)。这是当前工作基线，原样保留 Word 修订痕迹、44 条批注和作者回复。[10 月无批注稿](manuscript/previous/2026-10-11-figure-resolution.docx) 提供与 11 幅稿件图对应的高清版本，文字以 11 月稿为准。
2. 阅读 [交接说明](docs/HANDOFF.md) 和 [方法与证据索引](docs/METHOD-AND-EVIDENCE.md)，先确定哪些论文陈述能使用现有结果。
3. 按 [图件索引](figures/README.md) 找论文嵌入图、高清前一版和可编辑材料。按每个案例的来源清单定位原始文件与运行证据。
4. 运行 [离线验证与复算](docs/REPRODUCE.md)。验证无需 Neo4j、CAD 或模型服务。

| 路径 | 内容 |
| --- | --- |
| [manuscript](manuscript) | 当前 Word 稿、对照稿、较早的 Markdown 参考稿与 38 条书目对应文件 |
| [data/raw](data/raw) | 两案原始 STEP、虎钳装配图与零件图、设计说明及电池 HTML/PDF 工艺资料 |
| [data/processed](data/processed) | 两案 Neo4j 节点与关系快照、统计及历史导出 |
| [results/vise](results/vise) · [results/battery](results/battery) | 案例底稿、结构化计划、图谱三元组、门控、干涉采样、运行事件及来源清单 |
| [src](src) | 两套案例实际源码提交、CAD viewer 和工作区留存的知识图谱构建代码 |
| [figures](figures) | 11 幅论文图及图源、图注候选、辅助脚本和电池六步补充结果图 |
| [docs](docs) | 归档来源、证据边界、复算命令和交接事项 |

查找文件的来路可用 [原始位置索引](docs/source-files.json)。已保存证据里的 Windows 路径属于历史记录，见两案的 source-inventory.json 寻找仓库对应文件。归档完整性用 [文件清单](docs/archive-manifest.json) 复核。
