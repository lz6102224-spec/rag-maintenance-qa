"""FastAPI 服务。

启动：
    uvicorn app.main:app --reload --port 8000
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src import config
from src.generate import answer as gen_answer
from src.retrieve import Retriever

app = FastAPI(title="工业维修知识库问答", version="0.1.0")

_retriever: Retriever | None = None


def get_retriever() -> Retriever:
    global _retriever
    if _retriever is None:
        _retriever = Retriever()
    return _retriever


class AskRequest(BaseModel):
    question: str
    doc_id: str | None = None


@app.get("/")
def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "index_ready": config.INDEX.exists(),
        "children_jsonl": config.CHILDREN_JSONL.exists(),
    }


@app.post("/ask")
def ask(req: AskRequest):
    r = get_retriever()
    result = gen_answer(req.question, r)
    hits = result.get("hits", [])

    if req.doc_id:
        hits = [h for h in hits if h["doc_id"] == req.doc_id]

    return {
        "question": req.question,
        "answer": result["answer"],
        "refused": result.get("refused", False),
        "degraded": result.get("degraded", False),
        "citations": result.get("citations", []),
        "top_score": hits[0]["score"] if hits else None,
    }
