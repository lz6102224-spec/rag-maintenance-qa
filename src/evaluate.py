"""评估：Hit@5、MRR@10、拒答准确率，以及四组消融实验。

用法：
    python -m src.evaluate                 # 跑全部四组
    python -m src.evaluate --config D_full # 只跑一组
"""

import json
import sys

from src import config
from src.retrieve import Retriever

CONFIGS = {
    "A_vec_only": {"use_bm25": False, "use_rerank": False, "use_parent": False, "use_rewrite": False},
    "B_hybrid": {"use_bm25": True, "use_rerank": False, "use_parent": False, "use_rewrite": False},
    "C_hybrid_parent": {"use_bm25": True, "use_rerank": False, "use_parent": True, "use_rewrite": False},
    "D_full": {"use_bm25": True, "use_rerank": True, "use_parent": True, "use_rewrite": False},
    "E_rewrite": {"use_bm25": True, "use_rerank": True, "use_parent": True, "use_rewrite": True},
}


def load_child_parent() -> dict[int, int]:
    """子块 -> 父块映射。

    评估口径按父块算：检索命中同一父块下的任意子块，回填后交给用户的都是
    整个父块，答案就在里面。按子块 id 严格匹配会低估系统——一个父块被切成
    三个子块时，命中第二块和命中第一块对用户没有区别。
    """
    rows = [json.loads(l) for l in open(config.CHILDREN_JSONL, encoding="utf-8")]
    return {r["id"]: r["parent_id"] for r in rows}


def load_eval(path=config.EVAL) -> list[dict]:
    if not path.exists():
        print(f"[eval] 找不到评估集 {path}")
        sys.exit(1)
    return [json.loads(l) for l in open(path, encoding="utf-8")]


def run_one(name: str, cfg: dict, items: list[dict], child_parent: dict[int, int]) -> dict:
    retriever = Retriever(**cfg)
    pos = [x for x in items if x["type"] != "negative"]
    neg = [x for x in items if x["type"] == "negative"]

    hits, mrrs, details = [], [], []
    for item in pos:
        res = retriever.search(item["query"], top_n=10)
        # 命中结果自带 parent_id，不用再查映射表
        got = [h["parent_id"] for h in res]
        # gold_parents 由 scripts/migrate_gold.py 生成，重切子块后仍然有效
        want = set(item.get("gold_parents") or [child_parent.get(g, -2) for g in item["gold"]])

        h5 = 1.0 if set(got[:5]) & want else 0.0
        m = next((1.0 / i for i, p in enumerate(got[:10], start=1) if p in want), 0.0)
        rank = next((i for i, p in enumerate(got, start=1) if p in want), 0)

        hits.append(h5)
        mrrs.append(m)
        details.append({"id": item["id"], "type": item["type"], "hit5": h5, "rank": rank})

    # 拒答阈值是基于重排分数的，未启用重排的配置下这个指标没有意义，直接跳过
    refused = None
    if cfg.get("use_rerank") and neg:
        refused = 0
        for item in neg:
            res = retriever.search(item["query"], top_n=1)
            if not res or res[0]["score"] < config.REFUSE_THRESHOLD:
                refused += 1

    by_type: dict[str, list[float]] = {}
    for d in details:
        by_type.setdefault(d["type"], []).append(d["hit5"])

    return {
        "name": name,
        "hit5": sum(hits) / len(hits) if hits else 0.0,
        "mrr10": sum(mrrs) / len(mrrs) if mrrs else 0.0,
        "refuse_acc": refused / len(neg) if (refused is not None and neg) else None,
        "by_type": {k: sum(v) / len(v) for k, v in by_type.items()},
        "details": details,
    }


def main(only: str | None = None):
    items = load_eval()
    child_parent = load_child_parent()
    pos = sum(1 for x in items if x["type"] != "negative")
    neg = len(items) - pos
    print(f"[eval] 评估集 {len(items)} 条（{pos} 正 + {neg} 负），口径：按父块匹配\n")

    names = [only] if only else list(CONFIGS)
    results = []
    for name in names:
        r = run_one(name, CONFIGS[name], items, child_parent)
        results.append(r)
        acc = f"{r['refuse_acc']:.3f}" if r["refuse_acc"] is not None else "-"
        print(f"{name:<18} Hit@5={r['hit5']:.3f}  MRR@10={r['mrr10']:.3f}  拒答={acc}")

    print("\n分题型 Hit@5：")
    types = sorted({t for r in results for t in r["by_type"]})
    header = "组".ljust(18) + "".join(t.ljust(14) for t in types)
    print(header)
    for r in results:
        row = r["name"].ljust(18) + "".join(f"{r['by_type'].get(t, 0):.3f}".ljust(14) for t in types)
        print(row)

    out = config.ROOT / "eval" / "results.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[eval] 明细已写入 {out}")


if __name__ == "__main__":
    args = sys.argv[1:]
    only = None
    if "--config" in args:
        i = args.index("--config")
        only = args[i + 1] if i + 1 < len(args) else None
    elif args:
        only = args[0]
    if only and only not in CONFIGS:
        print(f"[eval] 未知配置 {only}，可选：{', '.join(CONFIGS)}")
        sys.exit(1)
    main(only)
