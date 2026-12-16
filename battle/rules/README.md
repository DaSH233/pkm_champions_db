# 双打规则包

基础数据由根目录 manifest.json 锁定，战斗规则及参考属性表由本目录 manifest.json 独立锁定。文件摘要均为 SHA-256，计算前将 CRLF 转成 LF。rules-v1.0.3 对应基础数据 1.3.1-r4，三套预设的结算规则保持不变。

| 包名 | 作用 |
|---|---|
| md | M-D 闭表，六选四，允许超级进化，回合上限 120 |
| mc | M-C 闭表，六选四，允许超级进化，回合上限 120 |
| lab | M-D 上的实验配置，含 Solar Pulse、Ember Guard、Dawn Charm 和低 HP 基础伤害加成 |

mc 和 md 选择引擎已有赛季。lab 是自定义实验，使用新名称需要对应的队伍。引擎不会根据描述文本自动生成效果。battle/typechart.json 以攻击属性为行、防御属性为列，省略倍率 1，含 18 个常规属性和 stellar 占位行，仅供特征计算和检查，实际结算由模拟器处理。

在本库根目录用 Python 3.10+ 及 [pkm-battle-engine 0.2.0](https://github.com/DaSH233/pkm_battle_engine/releases/tag/v0.2.0) 加载规则。

```python
from pkm_battle_engine import BattleRules
rules = BattleRules.parse({"rule_pack": "lab"}, db_dir=".")
print(rules.snapshot()["sha256"])
```

新增包使用扁平 JSON 文件，显式填写 format，不能嵌套 rule_pack。用 {"lua":"lab_damage"} 引用同目录脚本。每个脚本至少由一个包引用。[字段及限制](https://github.com/DaSH233/pkm_battle_engine/blob/v0.2.0/docs/battle-rules.md)由模拟器维护。

```sh
python3 scripts/rules.py
python3 scripts/rules.py --compile
```

第一条仅依赖标准库，第二条还会用指定 SDK 解析所有规则并验证快照。修改后用 python3 scripts/rules.py --write 新版本号 --compile 重建清单并复核。规则文件、脚本和清单一同提交。
