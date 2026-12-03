"""把自动生成的评估题改写成维修工的真实问法。

为什么必须改：`gen_eval.py` 是从正文抽词拼题的，产出的句子贴近手册原文。
q013-q020 甚至是"章节标题 + 怎么处理"，本身没有可检索的实体——BM25 靠字面
重合就能蒙对，命中率虚高，测不出系统的真实水平。

改写原则：
1. 只改 query 文本，gold / gold_parents 一律不动。问题指向同一答案，标注就还有效
2. 用维修工的口语，不用手册措辞：说"怎么清""不消""是哪个码"，不说"故障排除"
3. 故障码题打散句式，避免 12 条题共用同一个模板
4. 语义题必须落到具体症状，不能只报章节名

用法：
    python scripts/rewrite_eval.py            # 写入 eval/queries.jsonl
    python scripts/rewrite_eval.py --dry-run  # 只打印对照
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config  # noqa: E402

# 故障码题：原来 12 条全是 "X 报警是什么原因，怎么处理"，句式统一到可以背下来
FAULT = {
    "q001": "F07011 报出来了怎么清",
    "q002": "设备报 F07860 是什么问题",
    "q003": "出现 A07926 报警怎么处理",
    "q004": "A07910 一直不消是什么原因",
    "q005": "F07862 故障怎么排查",
    "q006": "V90 报 F52984 是什么意思",
    "q007": "A05000 报警是什么情况",
    "q008": "驱动器报 A52901 怎么解决",
    "q009": "A7461 是什么意思",
    "q010": "F7491 故障出现后怎么处理",
    "q011": "报了 A7585 是什么原因",
    "q012": "F1910 一直报警怎么清掉",
}

# 语义题：原来 8 条都是 "章节标题 + 怎么处理"，改成落到具体症状/诉求
SEMANTIC = {
    "q013": "ACS580 现在报的故障代码在哪个参数里看",
    "q014": "泵的输送流量太小，可能是什么原因",
    "q015": "G120 出故障的时候怎么提示出来",
    # 原题 gold 是 g120 4.2 故障列表开头，改成反向查询（症状 -> 码），指向同一父块
    "q016": "变频器显示内部软件错误，是哪个故障码",
    "q017": "泵在转但是不出水，是哪里出问题了",
    "q018": "V90 的振动测试标准是什么",
    "q019": "电机低速转的时候有振动，调哪个参数能压下去",
    "q020": "V90 的故障怎么复位",
}


def main(dry_run: bool = False):
    items = [json.loads(l) for l in open(config.EVAL, encoding="utf-8")]
    mapping = {**FAULT, **SEMANTIC}

    for item in items:
        new = mapping.get(item["id"])
        if not new:
            continue
        old = item["query"]
        item["query_original"] = old  # 保留原句，便于对比与回溯
        item["query"] = new
        print(f"{item['id']}  {old}\n     -> {new}")

    if dry_run:
        print("\n[dry-run] 未写入")
        return

    with open(config.EVAL, "w", encoding="utf-8") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"\n[rewrite] 改写 {len(mapping)} 条 -> {config.EVAL}")


if __name__ == "__main__":
    main("--dry-run" in sys.argv)
