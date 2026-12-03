"""把评估集里的 gold 从子块 id 迁移成父块 id。

为什么必须迁移：子块 id 是切分时按顺序自增的，任何切分参数调整都会让全部 id
位移，gold 直接失效。父块 id 来自章节枚举，只受 split_parents 影响，重切子块时
保持稳定，是评估集唯一可靠的锚点。

迁移后 evaluate.py 优先读 gold_parents，原 gold 保留不动，便于回溯。

用法：
    python scripts/migrate_gold.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config  # noqa: E402


def main():
    child_parent = {
        r["id"]: r["parent_id"]
        for r in (json.loads(l) for l in open(config.CHILDREN_JSONL, encoding="utf-8"))
    }

    items = [json.loads(l) for l in open(config.EVAL, encoding="utf-8")]
    changed = missing = 0

    for item in items:
        gold = item.get("gold") or []
        if not gold:
            item["gold_parents"] = []
            continue
        parents = []
        for cid in gold:
            pid = child_parent.get(cid)
            if pid is None:
                missing += 1
                continue
            if pid not in parents:
                parents.append(pid)
        if parents != gold:
            changed += 1
        item["gold_parents"] = sorted(parents)

    with open(config.EVAL, "w", encoding="utf-8") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    print(f"[migrate] {len(items)} 条，gold 变化 {changed} 条，找不到映射的子块 {missing} 个")
    for item in items[:6]:
        print(f"  {item['id']} gold={item.get('gold')} -> parents={item['gold_parents']}")


if __name__ == "__main__":
    main()
