"""全局配置。所有路径与模型名集中在这里，换机器只改这一个文件。"""

import os
from pathlib import Path

# HuggingFace 访问：默认走镜像，避免加载模型时联网校验被代理阻断。
# 模型已缓存、想完全跳过联网，可设 HF_HUB_OFFLINE=1
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

ROOT = Path(__file__).resolve().parent.parent

DATA = ROOT / "data"
RAW = DATA / "raw"
PAGES = DATA / "pages.jsonl"
CHILDREN_JSONL = DATA / "children.jsonl"
DB = DATA / "kb.db"
INDEX = DATA / "index.faiss"
EMBS = DATA / "embs.npy"
BM25 = DATA / "bm25.pkl"
EVAL = ROOT / "eval" / "queries.jsonl"

EMBED_MODEL = "BAAI/bge-m3"
RERANK_MODEL = "BAAI/bge-reranker-v2-m3"
LLM_MODEL = "qwen2.5:3b-instruct-q4_K_M"
OLLAMA_URL = "http://localhost:11434/api/generate"

# 切分参数
CHILD_SIZE = 300
CHILD_OVERLAP = 50
CHILD_MIN = 80
PARENT_MAX = 1500

# 向量化参数
# bge-m3 默认 max_seq_length=8192，8G 显存上跑长序列 batch 会直接 OOM。
# 子块本身只有 300-500 字，512 token 足够覆盖，超长表格会被截断。
MAX_SEQ_LEN = 512
EMBED_BATCH = 16

# 检索参数
K_VEC = 50
K_BM25 = 50
RRF_K = 60
TOP_N = 5

# 拒答阈值：重排最高分低于它就直接拒答。
# 初值来自经验，跑完负样本标定后应替换为实测值。
REFUSE_THRESHOLD = 0.45
