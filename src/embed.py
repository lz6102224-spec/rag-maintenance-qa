"""向量化与索引：子块 -> bge-m3 向量 -> FAISS；子块 -> BM25 倒排。

用法：
    python -m src.embed
"""

import json
import pickle
import re

import faiss
import jieba
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

from src import config

# 型号与故障码：AL.21 / P0x0211 / F0001 这类 token 必须整体保留，
# 一旦被 jieba 切碎，BM25 就再也匹配不上用户输入的原始串。
PROTECT = re.compile(r"[A-Z]{1,4}[.\-]?\d+[A-Za-z]*")


def tokenize(text: str) -> list[str]:
    specials = PROTECT.findall(text)
    rest = PROTECT.sub(" ", text)
    words = [w.strip() for w in jieba.lcut(rest) if w.strip()]
    return specials + words


def get_device() -> str:
    try:
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def load_model(name: str = config.EMBED_MODEL) -> SentenceTransformer:
    device = get_device()
    print(f"[embed] 加载 {name}（device={device}，首次会下载约 2.2GB）")
    model = SentenceTransformer(name, device=device)
    # 不设这个会按模型默认的 8192 token 处理，长表格块直接把显存打满
    model.max_seq_length = config.MAX_SEQ_LEN
    return model


def build(children_jsonl=config.CHILDREN_JSONL):
    children = [json.loads(line) for line in open(children_jsonl, encoding="utf-8")]
    texts = [c["text"] for c in children]
    print(f"[embed] 子块 {len(texts)} 条")

    model = load_model()
    embs = model.encode(
        texts,
        batch_size=config.EMBED_BATCH,
        normalize_embeddings=True,
        show_progress_bar=True,
    )
    embs = np.asarray(embs, dtype="float32")

    index = faiss.IndexFlatIP(embs.shape[1])
    index.add(embs)
    faiss.write_index(index, str(config.INDEX))
    np.save(config.EMBS, embs)
    print(f"[embed] 向量索引 {embs.shape} -> {config.INDEX.name}")

    corpus = [tokenize(t) for t in texts]
    bm25 = BM25Okapi(corpus, k1=1.5, b=0.6)
    with open(config.BM25, "wb") as f:
        pickle.dump({"bm25": bm25, "corpus": corpus}, f)
    print(f"[embed] BM25 索引 -> {config.BM25.name}")


if __name__ == "__main__":
    build()
