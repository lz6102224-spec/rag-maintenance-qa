"""检索调试命令行。阶段 3 的主力工具：先不接生成，直接看 top-5 是什么。

用法：
    python scripts/search_cli.py "AL.21 报警怎么处理"
    python scripts/search_cli.py "电机异响发烫" --no-rerank
    python scripts/search_cli.py "轴承型号" --top 10 --full
    python scripts/search_cli.py "F52984 是什么故障" --answer   # 走完整生成链路
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.retrieve import Retriever  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="+", help="查询语句")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--no-bm25", action="store_true", help="关掉 BM25 一路（对照用）")
    ap.add_argument("--no-rerank", action="store_true", help="关掉重排（对照用）")
    ap.add_argument("--no-parent", action="store_true", help="返回子块而非父块")
    ap.add_argument("--full", action="store_true", help="打印完整片段")
    ap.add_argument("--answer", action="store_true", help="接生成模型，输出带引用的答案")
    args = ap.parse_args()

    query = " ".join(args.query)
    r = Retriever(
        use_bm25=not args.no_bm25,
        use_rerank=not args.no_rerank,
        use_parent=not args.no_parent,
    )

    if args.answer:
        # 生成链路内部已做过检索，这里不再重复查一次
        from src.generate import answer as gen_answer

        res = gen_answer(query, r)
        print(f"\nQ: {query}\n")
        if res.get("refused"):
            from src import config

            top = res.get("top_score")
            why = (
                f"重排最高分 {top:.4f} 低于阈值 {config.REFUSE_THRESHOLD:.2f}"
                if top is not None
                else "生成结果没有任何合法引用"
            )
            print(f"[拒答] {why}")
            print(f"       {res['answer']}\n")
        else:
            print(res["answer"])
            if res.get("degraded"):
                print("\n[降级] 未连上生成模型（Ollama 未启动），以上为检索原文")
            check = res.get("citation_check")
            if check and not check["ok"]:
                print(f"\n[引用校验] 共 {check['total']} 处引用，合法 {check['valid']} 处")
            # 引用必须能核对，否则"带引用"只是装饰
            for c in res.get("citations", []):
                print(f"\n[{c['index']}] {c['doc']} 第 {c['page']} 页  {c.get('section', '')}")
                print(f"    {c['text'][:200].replace(chr(10), ' ')}")
        print()
        return

    hits = r.search(query, top_n=args.top)

    print(f"\nQ: {query}")
    print(f"   召回配置：bm25={r.use_bm25} rerank={r.use_rerank} parent={r.use_parent}\n")

    if not hits:
        print("  （无结果）")
        return

    for i, h in enumerate(hits, start=1):
        text = h["text"] if args.full else h["text"][:140].replace("\n", " ")
        print(f"[{i}] score={h['score']:.4f}  parent={h['parent_id']}  {h['doc_id']} 第 {h['page']} 页")
        print(f"    {h['section']}")
        print(f"    {text}\n")


if __name__ == "__main__":
    main()
