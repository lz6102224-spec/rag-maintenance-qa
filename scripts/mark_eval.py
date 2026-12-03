"""标注辅助：给定 query 和一个定位关键词，自动找出对应的子块 id。

用法：
    python scripts/mark_eval.py "AL.21 报警怎么处理" "AL.21" --type fault_code
    python scripts/mark_eval.py "6205 额定动载荷" "6205" --type param --append

不带 --append 时只打印，带 --append 时追加写入 eval/queries.jsonl。
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config  # noqa: E402


def guess_type(query: str) -> str:
    if re.search(r"[A-Z]{1,4}[.\-]?\d+", query):
        return "fault_code"
    if any(w in query for w in ("多少", "参数", "额定", "型号", "规格")):
        return "param"
    return "semantic"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("keyword", nargs="?", help="用于定位正确子块的关键词，不填则按 query 首词搜")
    ap.add_argument("--type", default=None)
    ap.add_argument("--limit", type=int, default=3, help="最多取几个子块作为 gold")
    ap.add_argument("--append", action="store_true")
    args = ap.parse_args()

    if not config.CHILDREN_JSONL.exists():
        print("还没有子块，先跑 python scripts/build_index.py")
        sys.exit(1)

    children = [json.loads(l) for l in open(config.CHILDREN_JSONL, encoding="utf-8")]
    kw = args.keyword or args.query.split()[0]
    matched = [c for c in children if kw in c["text"]][: args.limit]

    if not matched:
        print(f"没找到包含「{kw}」的子块，换个关键词试试")
        sys.exit(1)

    existing = 0
    if config.EVAL.exists():
        existing = sum(1 for line in open(config.EVAL, encoding="utf-8") if line.strip())

    item = {
        "id": f"q{existing + 1:03d}",
        "query": args.query,
        "gold": [c["id"] for c in matched],
        "type": args.type or guess_type(args.query),
    }

    print(f"\n命中 {len(matched)} 个子块：")
    for c in matched:
        print(f"  id={c['id']}  parent={c['parent_id']}  {c['text'][:70]}...")

    line = json.dumps(item, ensure_ascii=False)
    print(f"\n{line}")

    if args.append:
        config.EVAL.parent.mkdir(parents=True, exist_ok=True)
        with open(config.EVAL, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        print(f"\n已追加到 {config.EVAL}")


if __name__ == "__main__":
    main()
