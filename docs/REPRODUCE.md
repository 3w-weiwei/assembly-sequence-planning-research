# 离线验证与结果复算

在仓库根目录运行。Python 3.11 或更高版本可执行归档校验。验证检查文件哈希、来源清单、Neo4j 关系端点、两案 DAG、虎钳采样与报告，以及图 1–11 和当前稿件嵌入图的逐字节对应。

```bash
python scripts/verify_archive.py
```

## 用归档输入复算两案

两条结果构建命令使用各自的源码快照。只需为独立 Python 环境安装 Pydantic 2。本仓库验收使用 Python 3.12.14和 Pydantic 2.13.5。

```bash
python -m pip install pydantic==2.13.5
python scripts/rebuild_offline.py vise --output-dir .local-rebuild/vise
python scripts/rebuild_offline.py battery --output-dir .local-rebuild/battery
```

虎钳复算读取预存的 V05 干涉报告，调用 5fc4e26 的 build_plan、EvidenceGate 与指标函数。电池复算读取原始 HTML 和归档的 B05 CAD 证据，调用 e423152 的结果构建入口。脚本会比对复算指标与归档结果，并核对虎钳报告引用指向仓库内的 V05。由于历史原始路径写入了部分证据定位字段，输出计划文件的字节可能与归档不同。

## CAD、图稿与在线环境

- 如需重跑几何检查，使用 [虎钳 OCC 脚本](../src/vise/harness/scripts/run_vise_interference.py)、完成版 STEP 和 [路径配置](../src/vise/harness/config/vise_interference_candidates.json)。原有说明使用 Python 3.12 与 pythonOCC/OpenCascade 7.9.0。几何复跑和完整序列碰撞检查尚未在本仓库环境重新执行。
- 图件可直接从 SVG 继续编辑。[制图脚本](../figures/tooling) 保留原工作流实现，部分脚本包含原始工作区绝对路径和 Inkscape、Electron、D3 或字体依赖。迁移时通过图件索引和来源清单映射路径，并对照稿件嵌入 PNG 校正导出。
- 完整在线流程使用对应案例目录的 harness、only_viewer、Neo4j 和模型连接配置。使用 .env.example 配置自己的连接，避免在词汇表或笔记写真实凭据。源代码中的 lib、模型和 CAD 接口依赖以各目录内说明为准。
- Neo4j 快照现可离线检查。恢复新数据库时按标签、节点属性、边类型和边属性导入。索引、约束和服务配置需独立恢复，见 [图谱数据说明](../data/processed/README.md)。
