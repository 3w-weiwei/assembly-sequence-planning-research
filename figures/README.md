# 论文正文用图

下表直达 [2026 年 11 月 3 日 Word 修订稿](../manuscript/current/2026-11-03-annotated.docx) 实际使用的 11 张 PNG。按 Word 正文图号、图注和图片关系取出，每张都与稿件嵌入文件逐字节一致。

| 图号 | 图件 | 正文用图 |
| --- | --- | --- |
| 图 1 | 两阶段装配序列规划总体框架 | [查看 PNG](fig-01/manuscript.png) |
| 图 2 | 装配知识模式与三层知识图谱 | [查看 PNG](fig-02/manuscript.png) |
| 图 3 | 在线多智能体证据闭环装配规划流程 | [查看 PNG](fig-03/manuscript.png) |
| 图 4 | KRA、PFA、VES 的职责与工作机制 | [查看 PNG](fig-04/manuscript.png) |
| 图 5 | 机用虎钳产品及案例输入资料 | [查看 PNG](fig-05/manuscript.png) |
| 图 6 | 机用虎钳知识图谱全局结构与局部子图 | [查看 PNG](fig-06/manuscript.png) |
| 图 7 | 机用虎钳案例的局部证据与几何反馈 | [查看 PNG](fig-07/manuscript.png) |
| 图 8 | 机用虎钳结构化候选装配序列与步骤工艺语义 | [查看 PNG](fig-08/manuscript.png) |
| 图 9 | 锂电池模组产品及案例输入资料 | [查看 PNG](fig-09/manuscript.png) |
| 图 10 | 锂电池模组知识图谱全局结构与局部子图 | [查看 PNG](fig-10/manuscript.png) |
| 图 11 | 锂电池模组的工序映射与候选构建过程 | [查看 PNG](fig-11/manuscript.png) |

## 旧版和可编辑源

- 每个图号目录的 `october-high-resolution.png` 来自 10 月无批注稿。引用现稿插图时，请使用上表链接。
- `source/` 内是可编辑候选和制图说明。历史编号曾调整，原图 6 的虎钳轨迹对应现稿图 7，原图 8 的电池轨迹对应现稿图 11。
- [电池六步候选结果](supplement-battery-sequence) 是补充结果图，附 CAD 阶段素材。[制图工具及输入](tooling) 供修改和再导出。

[逐图核对记录](index.json) 保存稿件图注、Word 内部文件、像素尺寸、SHA-256 与候选源路径。可在仓库根目录运行 `python scripts/verify_archive.py` 重新核对。
