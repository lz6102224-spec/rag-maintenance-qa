"""评估集自动生成：从手册正文里抽真实故障码，反推问题。

踩过的坑：
- 章节标题里通常没有故障码（「04 警告和故障信息」下面才是一张故障码表），
  所以不能从标题抽，必须从子块正文里抽。
- 通用问题（「安装要注意什么」）在多份手册里都有对应章节，gold 无法唯一，
  会让评估失真，因此只用故障码题和明确的异常现象题。

用法：
    python scripts/gen_eval.py                 # 输出 eval/queries.auto.jsonl
    python scripts/gen_eval.py --codes 20 --topics 10
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config  # noqa: E402

# 西门子 / ABB 风格故障码：F0001、A0501、F31100
FAULT = re.compile(r"(?<![A-Za-z0-9])([FA]\d{4,5})(?![0-9])")

# 标题里出现这些词，说明这一节在讲一个具体异常，可以据此提问
SYMPTOM = re.compile(r"(异常|过高|过低|过载|过热|振动|泄漏|噪音|异响|报警|故障)")

NEGATIVES = [
    "这台设备的保修期多久",
    "备件价格是多少",
    "厂家的售后服务电话是多少",
    "怎么申请上门维修",
    "设备的出厂日期在哪里看",
    "有没有配套的上位机软件下载",
    "这台设备符合哪个国家标准",
    "代理商联系方式",
    "发票怎么开",
    "有没有培训课程",
    "设备重量是多少",
    "包装尺寸多大",
    "可以租用吗",
    "二手设备怎么估价",
    "设备颜色有几种",
]


def build(n_codes: int = 20, n_topics: int = 10, max_per_doc: int = 6):
    children = [json.loads(l) for l in open(config.CHILDREN_JSONL, encoding="utf-8")]

    # ---------- 故障码题 ----------
    code_to_children: dict[str, list[dict]] = defaultdict(list)
    for c in children:
        for code in set(FAULT.findall(c["text"])):
            code_to_children[code].append(c)

    # 故障码也会出现在参数说明里（"参见：F07011"），那里不是答案。
    # 真正的答案在「故障和报警列表」「诊断」这类章节，gold 只从这里取。
    FAULT_SECTION = ("故障", "报警", "诊断", "警告", "Fault", "Troubleshoot")

    def is_answer(cs: list[dict]) -> bool:
        return any(k in c["section"] for c in cs for k in FAULT_SECTION)

    cand = [(code, cs) for code, cs in code_to_children.items() if is_answer(cs)]
    cand.sort(key=lambda x: -len(x[1]))

    # 按文档配额：不限制的话 848 页的 g120 会吃掉全部名额，测不出跨文档检索
    per_doc: dict[str, int] = defaultdict(int)
    items = []
    for code, cs in cand:
        gold_src = [c for c in cs if any(k in c["section"] for k in FAULT_SECTION)]
        doc = gold_src[0]["doc_id"]
        if per_doc[doc] >= max_per_doc:
            continue
        per_doc[doc] += 1
        items.append(
            {
                "query": f"{code} 报警是什么原因，怎么处理",
                "gold": [c["id"] for c in gold_src[:3]],
                "type": "fault_code",
                "section": gold_src[0]["section"][:60],
                "doc_id": doc,
            }
        )
        if len(items) >= n_codes:
            break

    # ---------- 异常现象题 ----------
    by_parent: dict[int, list[dict]] = defaultdict(list)
    for c in children:
        by_parent[c["parent_id"]].append(c)

    topic_items, seen = [], set()
    for pid, cs in by_parent.items():
        section = cs[0]["section"]
        if len(section) < 6 or len(section) > 30:
            continue
        if not SYMPTOM.search(section):
            continue
        if any(ch.isdigit() for ch in section[:2]):
            # 去掉章节号前缀，只留标题文字
            section_clean = re.sub(r"^\d+(\.\d+)*\s*", "", section).strip()
        else:
            section_clean = section.strip()
        if len(section_clean) < 5 or section_clean in seen:
            continue
        seen.add(section_clean)
        topic_items.append(
            {
                "query": f"{section_clean} 怎么处理",
                "gold": [c["id"] for c in cs[:3]],
                "type": "semantic",
                "section": section[:60],
                "doc_id": cs[0]["doc_id"],
            }
        )

    items.extend(topic_items[:n_topics])

    for i, it in enumerate(items, start=1):
        it["id"] = f"q{i:03d}"
    for j, q in enumerate(NEGATIVES, start=len(items) + 1):
        items.append({"id": f"q{j:03d}", "query": q, "gold": [], "type": "negative"})

    out = config.ROOT / "eval" / "queries.auto.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")

    pos = len(items) - len(NEGATIVES)
    print(f"[gen_eval] 生成 {len(items)} 条（{pos} 正 + {len(NEGATIVES)} 负）-> {out}")
    print(f"          故障码题 {len(items[:n_codes])} 条，异常现象题 {min(n_topics, len(topic_items))} 条\n")
    for it in items[:10]:
        print(f"  {it['id']} [{it['type']:10}] {it['query']}")
        print(f"        gold={it['gold']}  ← {it['section']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", type=int, default=20)
    ap.add_argument("--topics", type=int, default=10)
    ap.add_argument("--per-doc", type=int, default=6)
    args = ap.parse_args()
    build(args.codes, args.topics, args.per_doc)
