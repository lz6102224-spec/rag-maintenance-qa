"""生成层：上下文组装、prompt、调用模型、引用校验、拒答。

没有本地模型时，answer() 会退化为返回检索到的原文片段（retrieval-only 模式），
这样在阶段 3 就能验证链路，不必等生成模型就位。
"""

import re

import requests

from src import config

CITE = re.compile(r"\[(\d+)\]")

SYSTEM_PROMPT = """你是一名工业设备维修助手。请严格依据下面提供的资料片段回答问题。

规则：
1. 只能使用资料片段中的信息，不得引入任何外部知识。
2. 每个结论后面必须标注来源片段编号，格式为 [1]、[2]。
3. 如果资料片段中没有答案，直接回答"知识库中未收录该问题的相关信息"，不要推测。
4. 涉及操作步骤时，按顺序列出，不要合并或省略。
5. 回答使用简洁的中文，不要复述问题。

资料片段：
{context}

用户问题：{question}
"""


def build_context(hits: list[dict], max_chars: int = 8000) -> str:
    blocks, total = [], 0
    for i, h in enumerate(hits, start=1):
        head = f"[片段 {i}] 来源：《{h['doc_id']}》 第 {h['page']} 页 · {h['section']}"
        body = h["text"]
        if total + len(body) > max_chars:
            body = body[: max(0, max_chars - total)]
        blocks.append(head + "\n" + body)
        total += len(body)
        if total >= max_chars:
            break
    return "\n\n".join(blocks)


def build_prompt(question: str, context: str) -> str:
    return SYSTEM_PROMPT.format(context=context, question=question)


def call_llm(prompt: str, model: str = config.LLM_MODEL, timeout: int = 180) -> str | None:
    """调用本地 Ollama。没装或没启动时返回 None，由上层降级。"""
    try:
        r = requests.post(
            config.OLLAMA_URL,
            json={"model": model, "prompt": prompt, "stream": False},
            timeout=timeout,
        )
        r.raise_for_status()
        return r.json().get("response", "").strip()
    except Exception as e:
        print(f"[generate] 调用本地模型失败：{e}")
        return None


def verify_citations(answer: str, n_context: int) -> dict:
    used = [int(x) for x in CITE.findall(answer)]
    valid = [c for c in used if 1 <= c <= n_context]
    return {
        "total": len(used),
        "valid": len(valid),
        "ok": len(used) > 0 and len(valid) == len(used),
    }


def answer(question: str, retriever, threshold: float = config.REFUSE_THRESHOLD) -> dict:
    hits = retriever.search(question)
    if not hits:
        return {"answer": "知识库中未收录该问题的相关信息", "citations": [], "refused": True, "hits": []}

    # 拒答第一道闸：最高重排分低于阈值
    if hits[0]["score"] < threshold:
        return {
            "answer": "知识库中未收录该问题的相关信息",
            "citations": [],
            "refused": True,
            "top_score": hits[0]["score"],
            "hits": hits,
        }

    context = build_context(hits)
    raw = call_llm(build_prompt(question, context))

    if raw is None:
        # 降级：没有生成模型，直接把最相关的原文交出去
        return {
            "answer": hits[0]["text"][:600],
            "citations": _citations(hits),
            "refused": False,
            "degraded": True,
            "note": "未连接本地模型，当前返回检索原文",
            "hits": hits,
        }

    check = verify_citations(raw, len(hits))
    if not check["ok"]:
        # 拒答第二道闸：一个合法引用都没有，说明模型在自由发挥
        if check["valid"] == 0:
            return {
                "answer": "未能找到可靠依据，以下为检索到的相关原文，请自行核对。",
                "citations": _citations(hits),
                "refused": True,
                "citation_check": check,
                "hits": hits,
            }

    return {
        "answer": raw,
        "citations": _citations(hits),
        "refused": False,
        "citation_check": check,
        "hits": hits,
    }


def _citations(hits: list[dict]) -> list[dict]:
    return [
        {
            "index": i,
            "doc": h["doc_id"],
            "page": h["page"],
            "section": h["section"],
            "text": h["child_text"][:200],
        }
        for i, h in enumerate(hits, start=1)
    ]
