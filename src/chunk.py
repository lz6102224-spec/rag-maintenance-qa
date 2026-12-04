"""父子块切分：把按页文本还原成章节，再切成父块与子块。

用法：
    python -m src.chunk
"""

import json
import re
import sqlite3

from src import config

# 匹配 "4.3.7 AL.21 过载" 这类带编号的标题。
# 编号限制在 1-2 位、最多三级：参数手册里的 "40.08" 这类参数号不应被当成章节号。
HEADING = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,2})\s+([^\d\s].{1,38})$")

# 故障条目起点。手册里有三种排版，都要覆盖：
#   v90  "F52984：未配置增量式编码器电机"   —— 码 + 冒号 + 标题同一行
#   g120 "F07860 (A) 外部故障 1"            —— 码 + 类型标记 (A)/(F) + 标题
#   g120 "F01000\n内部软件错误"             —— 码独占一行，标题在下一行
# 必须锚在行首，否则参数说明里的"参见：F52984"也会被当成条目起点。
#
# 第三种（类型标记）是后补的：西门子 G120 的故障和报警列表统一写成
# "F07860 (A) 外部故障 1"，码后面既不是冒号也不是换行。漏掉它会导致
# 整张故障表退回按字数硬切，子块从半个词开始（实测 "范围之外" 被切成
# "围之外"），故障码题直接检索不到。
FAULT_ENTRY = re.compile(r"^([FA]\.?\d{4,5})\s*(?:[:：]|[(（][AF][)）]|$)", re.M)

# 判定故障列表的前提：章节名必须命中这些词。
# 少了这个前提，参数列表里被换行断开的"参见：A07891, ..., F07936"续行
# （F07936 独占一行）会被误判成故障条目——实测 g120 参数列表里有 219 处。
FAULT_SECTION = ("故障", "报警", "诊断", "警告", "Fault", "Alarm", "Troubleshoot")

SCHEMA = """
CREATE TABLE IF NOT EXISTS parents (
  id          INTEGER PRIMARY KEY,
  doc_id      TEXT NOT NULL,
  doc_title   TEXT,
  section     TEXT,
  page_start  INTEGER,
  page_end    INTEGER,
  type        TEXT DEFAULT 'text',
  text        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS children (
  id          INTEGER PRIMARY KEY,
  parent_id   INTEGER NOT NULL,
  seq         INTEGER,
  text        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_children_parent ON children(parent_id);
CREATE INDEX IF NOT EXISTS idx_parents_doc ON parents(doc_id);
"""


def is_heading(line: str) -> bool:
    """判断一行是不是章节标题。

    参数手册里混着大量 "P0001 = 0"、"40.08 参数集" 这类内容行，判定过宽会把
    每一行都切成一个父块，父子块机制直接失效。下面几条是踩过坑之后加的：
    """
    line = line.strip()
    if not line or len(line) > 46:
        return False
    # 参数赋值行、映射行不是标题
    if "=" in line or "→" in line:
        return False
    # 以标点收尾的是句子不是标题
    if line.endswith(("。", "，", "；", "：", ",", ";")):
        return False

    m = HEADING.match(line)
    if not m:
        return False

    num, title = m.group(1), m.group(2)
    # 一级编号超过 20 的多半是参数号而非章号
    if int(num.split(".")[0]) > 20:
        return False
    # 标题里得有实质文字：两个以上汉字，或三个以上连续字母
    if not re.search(r"[\u4e00-\u9fa5]{2,}|[A-Za-z]{3,}", title):
        return False
    return True


def split_parents(pages: list[dict]) -> list[dict]:
    """把按页文本聚成父块（一个小节一个父块）。"""
    parents: list[dict] = []
    cur: dict | None = None

    def flush():
        nonlocal cur
        if cur and len(cur["text"].strip()) > 20:
            parents.append(cur)
        cur = None

    for p in pages:
        for line in p["text"].split("\n"):
            s = line.strip()
            if not s:
                continue
            if is_heading(s):
                flush()
                cur = {
                    "doc_id": p["doc_id"],
                    "doc_title": p["doc_id"],
                    "section": s,
                    "page_start": p["page_no"],
                    "page_end": p["page_no"],
                    "type": "text",
                    "text": s + "\n",
                }
            else:
                if cur is None:
                    cur = {
                        "doc_id": p["doc_id"],
                        "doc_title": p["doc_id"],
                        "section": "文档开头",
                        "page_start": p["page_no"],
                        "page_end": p["page_no"],
                        "type": "text",
                        "text": "",
                    }
                cur["text"] += s + "\n"
                cur["page_end"] = p["page_no"]

        # 表格单独成块：整块保留，不参与子块切分
        for md in p.get("tables", []):
            parents.append(
                {
                    "doc_id": p["doc_id"],
                    "doc_title": p["doc_id"],
                    "section": f"{p['doc_id']} 第 {p['page_no']} 页 表格",
                    "page_start": p["page_no"],
                    "page_end": p["page_no"],
                    "type": "table",
                    "text": md,
                }
            )
    flush()
    return parents


def split_children(text: str, size: int, overlap: int, min_len: int) -> list[str]:
    """父块内部按段落聚合成子块，相邻子块重叠。"""
    paras = [x.strip() for x in text.split("\n") if x.strip()]
    chunks: list[str] = []
    buf = ""
    for para in paras:
        if len(buf) + len(para) <= size:
            buf += para
        else:
            if buf:
                chunks.append(buf)
            # overlap=0 时不能写 buf[-overlap:]：Python 里 buf[-0:] 等于整个 buf，
            # 会把上一块的全部内容带进下一块，越切越长且内容重复
            tail = buf[-overlap:] if overlap > 0 else ""
            buf = tail + para
    if buf:
        chunks.append(buf)
    return [c for c in chunks if len(c) >= min_len]


def is_fault_list(section: str, text: str) -> bool:
    """章节属于故障/报警/诊断，且出现 3 个以上行首故障码，判定为故障列表。

    阈值取 3 而不是 1：调试、接线章节里常有一句"如未识别到伺服电机，则会发生
    故障 F52984"，这类顺带提及不该触发结构化切分。
    """
    if not any(k in section for k in FAULT_SECTION):
        return False
    return len(set(FAULT_ENTRY.findall(text))) >= 3


def split_faults(text: str, prefix: str, size: int, min_len: int) -> list[str]:
    """按故障码边界切分，一条故障一个子块。

    为什么不能按字数切：300 字硬切会把上一条故障的尾巴带进下一条，一个子块里
    出现两三个码，交叉编码器看到的是"一堵码墙"，分不清哪个码才是本块主题，
    重排时反而输给正文里顺带提及该码的调试段落。

    每个子块补上章节名，让它在脱离父块后仍然自解释。
    """
    marks = [(m.start(), m.group(1)) for m in FAULT_ENTRY.finditer(text)]
    if not marks:
        return []

    chunks: list[str] = []
    # 第一个故障码之前的内容不能丢：章节标题、表头，以及"要应答故障，可如下
    # 进行""故障通过以下方式显示"这类总述，本身就是独立可回答的内容。
    # 丢掉它会让"故障怎么复位""故障怎么提示"这类问题完全检索不到。
    if marks[0][0] > 0:
        head_text = text[: marks[0][0]].strip()
        if len(head_text) >= min_len:
            chunks.append(head_text if prefix in head_text else f"{prefix}\n{head_text}")

    for i, (start, code) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        body = text[start:end].strip()
        if not body:
            continue
        if len(body) <= size:
            chunks.append(f"{prefix}\n{body}")
            continue
        # 超长条目（含多组原因/处理/注释）按段落切，后续块补上码，
        # 否则切出来的第二块不知道自己属于哪个故障
        for sub in split_children(body, size, 0, min_len):
            chunks.append(sub if code in sub else f"{prefix} {code}\n{sub}")
    return [c for c in chunks if len(c) >= min_len]


def split_table(text: str, prefix: str, size: int, min_len: int) -> list[str]:
    """表格按行切分，每个分块都带表头。

    表格块整块不切时问题很大：实测最大的表 46340 字，embedding 只取前 512
    token，后面的行永远检索不到。切分后每块保留表头，才能自解释"这一列是什么"。
    """
    lines = [ln for ln in text.split("\n") if ln.strip()]
    if not lines:
        return []

    header, sep, start = lines[0], "", 1
    # Markdown 表格第二行是 |---|---| 分隔行
    if len(lines) > 1 and re.fullmatch(r"\|?[\s\-:|]+\|?", lines[1].strip()):
        sep, start = lines[1], 2

    # 表头本身可能比子块还长，截断，否则每块都被表头撑爆
    cap = max(60, size // 3)
    if len(header) > cap:
        header = header[:cap] + "…"
    head = f"{prefix}\n{header}" + (f"\n{sep}" if sep else "")

    chunks: list[str] = []
    buf, rows = head, 0
    for line in lines[start:]:
        if rows and len(buf) + len(line) + 1 > size:
            chunks.append(buf)
            buf, rows = head, 0
        buf += "\n" + line
        rows += 1
    if rows:
        chunks.append(buf)
    return [c for c in chunks if len(c) >= min_len]


def _grams(text: str, n: int = 3) -> set[str]:
    """去掉 Markdown 表格符号后的字符 n-gram，用来判断两段内容是否重复。"""
    s = re.sub(r"[|\-\s]+|&nbsp;|<br>", "", text)
    return {s[i : i + n] for i in range(max(0, len(s) - n + 1))}


def find_duplicate_tables(parents: list[dict], ratio: float = 0.6) -> set[int]:
    """找出与同页文本块内容重复的表格块。

    PDF 的文本层本身包含表格文字，解析时同一张表会同时产出"文本块"和
    "表格块"，两份都索引会让同一份内容出现两次、互相挤占 Top-5。
    实测 725 页同时存在两种块，其中 69.5% 重合率超过 60%（中位 0.82）。

    返回 id(obj) 而不是下标：父块 id 是枚举出来的，删掉任何一个都会让后面
    的 id 全部位移，评估集里按父块 id 标注的 gold 就全废了。所以只跳过子块
    生成，父块本身保留。
    """
    by_page: dict[tuple, dict[str, list[dict]]] = {}
    for p in parents:
        by_page.setdefault((p["doc_id"], p["page_start"]), {}).setdefault(p["type"], []).append(p)

    dup: set[int] = set()
    for types in by_page.values():
        tables = types.get("table") or []
        texts = types.get("text") or []
        if not tables or not texts:
            continue
        text_grams: set[str] = set()
        for t in texts:
            text_grams |= _grams(t["text"])
        if not text_grams:
            continue
        for tb in tables:
            g = _grams(tb["text"])
            if g and len(g & text_grams) / len(g) > ratio:
                dup.add(id(tb))
    return dup


def build(pages_path=config.PAGES, db_path=config.DB, children_jsonl=config.CHILDREN_JSONL):
    pages = [json.loads(line) for line in open(pages_path, encoding="utf-8")]
    print(f"[chunk] 读入 {len(pages)} 页")

    parents = split_parents(pages)
    dup_tables = find_duplicate_tables(parents)
    print(f"[chunk] 父块 {len(parents)} 个（{len(dup_tables)} 个表格块与同页文本块重复，跳过索引）")

    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)

    rows = []
    child_count = 0
    fault_parents = 0
    for pid, p in enumerate(parents, start=1):
        conn.execute(
            "INSERT INTO parents (id, doc_id, doc_title, section, page_start, page_end, type, text)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (
                pid,
                p["doc_id"],
                p["doc_title"],
                p["section"],
                p["page_start"],
                p["page_end"],
                p["type"],
                p["text"],
            ),
        )
        # 表格块按行切分，每块带表头；故障列表按故障码边界切
        if id(p) in dup_tables:
            chunks = []
        elif p["type"] == "table":
            chunks = split_table(p["text"], p["section"], config.CHILD_SIZE, config.CHILD_MIN)
            if not chunks:
                chunks = [p["text"]]
        elif is_fault_list(p["section"], p["text"]):
            fault_parents += 1
            chunks = split_faults(p["text"], p["section"], config.CHILD_SIZE, config.CHILD_MIN)
            if not chunks:
                chunks = split_children(
                    p["text"], config.CHILD_SIZE, config.CHILD_OVERLAP, config.CHILD_MIN
                )
        else:
            chunks = split_children(
                p["text"], config.CHILD_SIZE, config.CHILD_OVERLAP, config.CHILD_MIN
            )
        for seq, c in enumerate(chunks, start=1):
            child_count += 1
            conn.execute(
                "INSERT INTO children (parent_id, seq, text) VALUES (?,?,?)",
                (pid, seq, c),
            )
            rows.append(
                {
                    "id": child_count,
                    "parent_id": pid,
                    "doc_id": p["doc_id"],
                    "section": p["section"],
                    "page_start": p["page_start"],
                    "text": c,
                }
            )

    conn.commit()
    conn.close()

    with open(children_jsonl, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"[chunk] 子块 {child_count} 个（其中 {fault_parents} 个父块按故障码边界切分）"
          f" -> {db_path.name}, {children_jsonl.name}")


if __name__ == "__main__":
    build()
