"""一键建库：解析 -> 切分 -> 向量化与索引。

用法：
    python scripts/build_index.py
    python scripts/build_index.py --skip-parse   # PDF 没变，只重跑切分与索引
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import chunk, embed, parse  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-parse", action="store_true")
    ap.add_argument("--skip-embed", action="store_true")
    args = ap.parse_args()

    if not args.skip_parse:
        print("=== 1/3 解析 PDF ===")
        parse.main()

    print("=== 2/3 父子块切分 ===")
    chunk.build()

    if not args.skip_embed:
        print("=== 3/3 向量化与索引 ===")
        embed.build()

    print("\n完成。试试：python scripts/search_cli.py \"AL.21 报警怎么处理\"")


if __name__ == "__main__":
    main()
