# 源码版本

| 目录 | 上游提交 | 用途 |
| --- | --- | --- |
| vise | 5fc4e26a33b54afa92099e8de8acb3157d59a5de | 虎钳几何取证与案例结果构建 |
| battery | e423152320a0f6f27546ccdc0170b7dcb03baaa1 | 电池作业指导书图谱构建、在线尝试与结果构建 |
| kg_construct | 工作区文件快照 | 跨源知识抽取、处理和 Neo4j 导入 |

两个案例保留独立的 harness 和 only_viewer 目录，避免合并时改变脚本对应的历史语义。两案的 V25、B19/B20 快照可与提交源码核对，三份脚本的差异均为换行格式。kg_construct 在原项目中未被跟踪，当前复制版已把说明中的连接密码换成占位值。查阅 [源码出处](revisions.json) 和 [复算说明](../docs/REPRODUCE.md)。
