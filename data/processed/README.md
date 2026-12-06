# 知识图谱处理数据

| 案例 | 图谱快照 | 节点数 | 关系数 |
| --- | --- | ---: | ---: |
| 机用虎钳 | [graph.json](vise/neo4j/graph.json) | 2,136 | 2,249 |
| 锂电池模组 | [graph.json](battery/neo4j/graph.json) | 1,761 | 4,701 |

两份 2026 年 10 月 11 日 Neo4j 只读导出均包含节点 ID、标签、属性，关系 ID、起终点、类型、属性。导出 ID 在各自快照内解析。电池另有一份 [绘图整理版](battery/neo4j/graph-for-illustrations.json) 和 [重建后审计](../../results/battery/案例二_原始资料/B17_neo4j_post_rebuild_audit.json)，审计保存约束和索引清单。

[虎钳早期 Cypher 导出](vise/neo4j/historical) 记录 2026 年 7 月 28 日完成版建模前的历史图谱。导入时应使用隔离的目标库。本文采用的快照范围以此页上方两份 JSON 为准。历史导出、后期快照和在线库属于各自的时间点。仓库当前没有原生数据库备份文件，未验证现行库的恢复。
