# E2 配对门控试验状态

按正式批次的 M3 首轮关口停止扩批。E2 候选、真值和四组配对调用尚未冻结或执行。原生 EvidenceGate 入口与两案归档参考位置保存在 [预检清单](../e1_closed_loop/preflight/input_manifest.json)，新的 OCC 逐对取证入口为 [geometry_engine.py](../e1_closed_loop/geometry_engine.py)。

接续时先冻结候选、独立真值和各候选允许的交付范围，再计算四组初始混淆矩阵及另表中的修复结果。保留电池前五步的限定交付范围。
