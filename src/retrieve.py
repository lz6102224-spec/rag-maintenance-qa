"""检索链路：查询改写 -> 双路召回 -> RRF 融合 -> 重排 -> top-n。

对外只暴露 Retriever.search()，四个开关用于消融实验：
    use_rewrite 是否把口语查询扩展到手册术语（只作用于 BM25 一路）
    use_bm25    是否启用 BM25 一路
    use_rerank  是否启用重排
    use_parent  是否把子块回填成父块（不影响检索结果，只影响返回内容）
"""

import json
import pickle
import sqlite3

import faiss
import numpy as np

from src import config
from src.embed import get_device, load_model, tokenize
from src.rewrite import expand_query


def rrf_fuse(rankings: list[list[tuple[int, float]]], k: int = 60) -> list[tuple[int, float]]:
    """倒数排名融合。只看排名不看分数，天然免疫两路分数量纲不同的问题。"""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, (idx, _) in enumerate(ranking, start=1):
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: -x[1])


class Retriever:
    def __init__(
        self,
        use_bm25: bool = True,
        use_rerank: bool = True,
        use_parent: bool = True,
        use_rewrite: bool = True,
    ):
        self.use_bm25 = use_bm25
        self.use_rerank = use_rerank
        self.use_parent = use_parent
        self.use_rewrite = use_rewrite

        self.model = None
        self.reranker = None
        self.index = None
        self.bm25 = None
        self.children: list[dict] = []
        self.parents: dict[int, dict] = {}

    # ---------- 惰性加载 ----------
    def _load(self):
        if self.index is not None:
            return

        self.children = [json.loads(l) for l in open(config.CHILDREN_JSONL, encoding="utf-8")]
        conn = sqlite3.connect(config.DB)
        conn.row_factory = sqlite3.Row
        for row in conn.execute("SELECT * FROM parents"):
            self.parents[row["id"]] = dict(row)
        conn.close()

        self.index = faiss.read_index(str(config.INDEX))
        self.model = load_model()

        if self.use_bm25:
            with open(config.BM25, "rb") as f:
                self.bm25 = pickle.load(f)["bm25"]

        if self.use_rerank:
            from sentence_transformers import CrossEncoder

            device = get_device()
            print(f"[retrieve] 加载重排模型（device={device}）")
            self.reranker = CrossEncoder(config.RERANK_MODEL, device=device, max_length=512)

    # ---------- 两路召回 ----------
    def _search_vec(self, query: str, k: int) -> list[tuple[int, float]]:
        q = self.model.encode([query], normalize_embeddings=True)
        q = np.asarray(q, dtype="float32")
        scores, idx = self.index.search(q, min(k, self.index.ntotal))
        return [(int(i), float(s)) for i, s in zip(idx[0], scores[0]) if i >= 0]

    def _search_bm25(self, query: str, k: int) -> list[tuple[int, float]]:
        tokens = tokenize(query)
        scores = self.bm25.get_scores(tokens)
        top = np.argsort(scores)[::-1][:k]
        # 0 分文档对重排毫无价值，直接过滤，避免污染候选池
        return [(int(i), float(scores[i])) for i in top if scores[i] > 0]

    # ---------- 重排 ----------
    def _rerank(self, query: str, candidates: list[tuple[int, float]], top_n: int):
        # 只取子块前 400 字送交叉编码器：再长下去 8G 显存跑不动，
        # 而且判断「这段有没有回答问题」前 400 字已经足够。
        pairs = [(query, self.children[i]["text"][:400]) for i, _ in candidates]
        scores = self.reranker.predict(pairs, batch_size=8)
        ranked = sorted(zip(candidates, scores), key=lambda x: -float(x[1]))
        return [(idx, float(s)) for (idx, _), s in ranked[:top_n]]

    # ---------- 对外入口 ----------
    def search(self, query: str, top_n: int = config.TOP_N) -> list[dict]:
        self._load()

        rankings = [self._search_vec(query, config.K_VEC)]
        if self.use_bm25:
            # BM25 只吃字面，把口语扩展成手册术语能显著提高召回；
            # 向量那一路仍用原句，塞进术语会让句向量偏移。
            bm_query = expand_query(query) if self.use_rewrite else query
            bm = self._search_bm25(bm_query, config.K_BM25)
            if bm:
                rankings.append(bm)

        fused = rrf_fuse(rankings, config.RRF_K)
        if not fused:
            return []

        # 多取一些候选，因为父块去重后条数会减少
        pool = top_n * 2 if self.use_parent else top_n
        if self.use_rerank:
            top = self._rerank(query, fused, pool)
        else:
            top = fused[:pool]

        hits = []
        seen_parents: set[int] = set()
        for idx, score in top:
            c = self.children[idx]
            pid = c["parent_id"]
            # 同一父块下的多个子块命中时只保留一条，否则回填后内容重复
            if self.use_parent and pid in seen_parents:
                continue
            seen_parents.add(pid)

            p = self.parents.get(pid, {})
            text = p.get("text", c["text"]) if self.use_parent else c["text"]
            hits.append(
                {
                    # 对外暴露子块自身的 id（1-based，与 children.jsonl 一致），
                    # 而不是 FAISS 的 0-based 下标，否则评估集的 gold 永远对不上
                    "child_id": c["id"],
                    "score": score,
                    "text": text,
                    "child_text": c["text"],
                    "parent_id": pid,
                    "doc_id": c.get("doc_id"),
                    "section": p.get("section", c.get("section")),
                    "page": p.get("page_start", c.get("page_start")),
                }
            )
            if len(hits) >= top_n:
                break
        return hits
