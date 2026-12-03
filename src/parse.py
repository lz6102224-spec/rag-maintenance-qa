"""PDF 解析：把每份手册拆成按页的文本 + 表格。

用法：
    python -m src.parse            # 解析 data/raw 下所有 PDF
"""

import json
import sys
from pathlib import Path

try:
    import pymupdf as fitz  # PyMuPDF 1.24+ 推荐写法
except ImportError:  # 兼容旧版本
    import fitz

from src import config


def parse_one(pdf_path: Path) -> list[dict]:
    """解析单个 PDF，返回按页的列表。"""
    doc = fitz.open(pdf_path)
    pages = []
    try:
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text")
            tables = []
            try:
                for tb in page.find_tables():
                    md = tb.to_markdown()
                    if md and len(md) > 20:
                        tables.append(md)
            except Exception:
                # find_tables 在某些 PDF 上会抛异常，表格丢失不影响主流程
                pass
            pages.append(
                {
                    "doc_id": pdf_path.stem,
                    "page_no": i,
                    "text": text,
                    "tables": tables,
                }
            )
    finally:
        doc.close()
    return pages


def main(raw_dir: Path | None = None, out_path: Path | None = None) -> None:
    raw_dir = raw_dir or config.RAW
    out_path = out_path or config.PAGES

    pdfs = sorted(Path(raw_dir).glob("*.pdf"))
    if not pdfs:
        print(f"[parse] {raw_dir} 下没有 PDF，先放几份手册进去")
        sys.exit(1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with out_path.open("w", encoding="utf-8") as f:
        for pdf in pdfs:
            pages = parse_one(pdf)
            for p in pages:
                f.write(json.dumps(p, ensure_ascii=False) + "\n")
            total += len(pages)
            empty = sum(1 for p in pages if len(p["text"].strip()) < 20)
            flag = f"  ⚠ {empty} 页几乎无文本，可能是扫描件" if empty else ""
            print(f"  {pdf.name}: {len(pages)} 页{flag}")

    print(f"[parse] 共 {total} 页 -> {out_path}")


if __name__ == "__main__":
    main()
