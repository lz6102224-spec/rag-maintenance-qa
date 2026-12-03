"""用正负样本的重排分数分布标定拒答阈值。

原来的 0.25 是拍脑袋定的，问题是它只有一个全局数字，说不清代价：
阈值调高会多拒掉真问题（漏答），调低会放过知识库没有的问题（胡答）。
这个脚本把两边的代价都算出来，选平衡点。

做法：对每条正样本和负样本各取 top-1 重排分，扫一遍阈值，算
  recall     = 正样本里没被误拒的比例（越高越好）
  specificity= 负样本里被正确拒掉的比例（越高越好）
  balanced   = 两者平均，选它最大的阈值

用法：
    python scripts/calibrate_threshold.py
    python scripts/calibrate_threshold.py --write   # 同时写回 config.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config  # noqa: E402
from src.retrieve import Retriever  # noqa: E402


def collect_scores(items: list[dict], retriever: Retriever) -> tuple[list[float], list[float]]:
    pos, neg = [], []
    for item in items:
        hits = retriever.search(item["query"], top_n=1)
        score = hits[0]["score"] if hits else 0.0
        if item["type"] == "negative":
            neg.append(score)
        else:
            pos.append(score)
    return pos, neg


def sweep(pos: list[float], neg: list[float]) -> list[dict]:
    rows = []
    lo, hi = max(neg) if neg else 0.0, min(pos) if pos else 1.0
    for i in range(1, 100):  # 0.01 ~ 0.99
        t = i / 100
        tp = sum(1 for s in pos if s >= t)
        tn = sum(1 for s in neg if s < t)
        recall = tp / len(pos) if pos else 0.0
        spec = tn / len(neg) if neg else 0.0
        # margin：阈值到两侧边界的最近距离。正负完全可分时，中间点最稳；
        # 只按 balanced 排序会选到贴着负样本边界的那个值，换一批数据就翻车
        margin = min(hi - t, t - lo)
        rows.append(
            {
                "t": t,
                "recall": recall,
                "spec": spec,
                "balanced": (recall + spec) / 2,
                "margin": margin,
            }
        )
    return rows


def describe(name: str, scores: list[float]):
    s = sorted(scores)
    n = len(s)
    if not n:
        print(f"  {name}: 无样本")
        return
    pct = lambda p: s[min(n - 1, int(p * n))]  # noqa: E731
    print(
        f"  {name} n={n}  min={s[0]:.4f}  p25={pct(0.25):.4f}  中位={pct(0.5):.4f}"
        f"  p75={pct(0.75):.4f}  max={s[-1]:.4f}"
    )


def main(write: bool = False):
    items = [json.loads(l) for l in open(config.EVAL, encoding="utf-8")]
    retriever = Retriever(use_bm25=True, use_rerank=True, use_parent=True)
    pos, neg = collect_scores(items, retriever)

    print(f"\n[calibrate] 正样本 {len(pos)} 条，负样本 {len(neg)} 条")
    describe("正样本 top-1 分", pos)
    describe("负样本 top-1 分", neg)

    rows = sweep(pos, neg)
    # 先保 balanced，再在并列最优里取余量最大的
    best = max(rows, key=lambda r: (round(r["balanced"], 6), r["margin"]))
    print(f"\n当前阈值 {config.REFUSE_THRESHOLD:.2f}：", end="")
    cur = next((r for r in rows if abs(r["t"] - config.REFUSE_THRESHOLD) < 1e-9), None)
    if cur:
        print(
            f"recall={cur['recall']:.3f}  specificity={cur['spec']:.3f}"
            f"  balanced={cur['balanced']:.3f}"
        )

    print("\n候选阈值（按 balanced、再按余量排序，取前 6）：")
    print(f"{'阈值':>6}  {'recall':>7}  {'specificity':>12}  {'balanced':>9}  {'余量':>7}")
    ranked = sorted(rows, key=lambda r: (-round(r["balanced"], 6), -r["margin"]))
    for r in ranked[:6]:
        print(
            f"{r['t']:>6.2f}  {r['recall']:>7.3f}  {r['spec']:>12.3f}"
            f"  {r['balanced']:>9.3f}  {r['margin']:>7.3f}"
        )

    print(
        f"\n建议阈值 {best['t']:.2f}（recall={best['recall']:.3f}, "
        f"specificity={best['spec']:.3f}, 到两侧边界余量 {best['margin']:.3f}）"
    )
    if pos and neg:
        print(f"分离区间 [{max(neg):.4f}, {min(pos):.4f}]")

    if write:
        path = config.ROOT / "src" / "config.py"
        text = path.read_text(encoding="utf-8")
        import re

        new_text, n = re.subn(
            r"^REFUSE_THRESHOLD = [\d.]+",
            f"REFUSE_THRESHOLD = {best['t']:.2f}",
            text,
            flags=re.M,
        )
        if n:
            path.write_text(new_text, encoding="utf-8")
            print(f"[calibrate] 已写回 {path}（{n} 处）")
        else:
            print("[calibrate] 没在 config.py 里找到 REFUSE_THRESHOLD，未写入")


if __name__ == "__main__":
    main("--write" in sys.argv)
