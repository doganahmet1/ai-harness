"""Bilgi bankası (RAG): belgeleri parçalara böl, embedding üret, hibrit ara.

Embedding: Ollama /api/embed (varsayılan bge-m3, çok dilli). Embedding alınamazsa belge yine eklenir ve
FTS5 (BM25) ile aranır. Arama: vektör benzerliği + BM25, Reciprocal Rank Fusion ile birleştirilir.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import httpx

try:
    import numpy as np
except ImportError:  # numpy yoksa sadece BM25
    np = None  # type: ignore

from .readers import chunk_text, read_document
from .storage import Store


STOP = {"için", "gibi", "nasıl", "neden", "nedir", "hangi", "kadar", "olan", "olarak", "şirket", "şirketin", "göre",
        "prosedür", "prosedürüne", "prosedürlerine", "mıdır", "midir", "müdür", "acaba", "lütfen", "bana", "bizim",
        "what", "which", "about", "according", "company", "policy"}


def query_terms(query: str) -> list[str]:
    words = re.findall(r"[\wçğıöşü]+", query.lower())
    return [w for w in words if len(w) > 3 and w not in STOP and not w.isdigit()]


def term_coverage(terms: list[str], text: str) -> float:
    """Sorgu kelimelerinin (kaba kök: ilk 4-5 harf) metinde geçme oranı — Türkçe ekleri kabaca tolere eder."""
    if not terms:
        return 1.0
    low = text.lower()
    return round(sum(1 for w in terms if w[: 4 if len(w) <= 7 else 5] in low) / len(terms), 2)


class Embedder:
    def __init__(self, cfg, transport: httpx.AsyncBaseTransport | None = None):
        self.cfg = cfg
        self._transport = transport

    def _root(self) -> str:
        return self.cfg.llm_base_url.rstrip("/").removesuffix("/v1")

    async def embed(self, texts: list[str]) -> list[list[float]] | None:
        if not texts or not self.cfg.embed_model:
            return None
        out: list[list[float]] = []
        try:
            async with httpx.AsyncClient(timeout=self.cfg.llm_timeout, transport=self._transport) as c:
                for i in range(0, len(texts), 16):
                    batch = texts[i:i + 16]
                    r = await c.post(f"{self._root()}/api/embed", json={"model": self.cfg.embed_model, "input": batch})
                    if r.status_code == 404:  # Ollama değil: OpenAI uyumlu dene
                        r = await c.post(f"{self.cfg.llm_base_url.rstrip('/')}/embeddings",
                                         json={"model": self.cfg.embed_model, "input": batch})
                        r.raise_for_status()
                        out.extend(d["embedding"] for d in r.json()["data"])
                        continue
                    r.raise_for_status()
                    out.extend(r.json()["embeddings"])
        except (httpx.HTTPError, KeyError, ValueError):
            return None
        return out if len(out) == len(texts) else None


def _to_blob(vec: list[float]) -> bytes | None:
    if np is None:
        return None
    a = np.asarray(vec, dtype=np.float32)
    n = np.linalg.norm(a)
    return (a / n if n else a).tobytes()


class KnowledgeBase:
    def __init__(self, store: Store, embedder: Embedder):
        self.store = store
        self.embedder = embedder

    async def add_text(self, text: str, title: str, source: str = "") -> dict[str, Any]:
        chunks = chunk_text(text)
        if not chunks:
            raise ValueError("Belgede metin bulunamadı")
        vecs = await self.embedder.embed([f"{title}\n{c}" for c in chunks])
        blobs = [_to_blob(v) for v in vecs] if vecs else [None] * len(chunks)
        doc_id = self.store.add_kb_doc(source or title, title, chunks, blobs)
        return {"id": doc_id, "title": title, "chunks": len(chunks), "embedded": vecs is not None}

    async def add_file(self, path: Path, title: str = "") -> dict[str, Any]:
        text = read_document(path)
        return await self.add_text(text, title or path.name, source=path.name)

    async def search(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        ranked: dict[int, dict[str, Any]] = {}
        scores: dict[int, float] = {}
        rrf_k = 60

        # 1) vektör araması
        if np is not None:
            rows = self.store.kb_all_embeddings()
            if rows:
                qv = await self.embedder.embed([query])
                if qv:
                    q = np.asarray(qv[0], dtype=np.float32)
                    q /= (np.linalg.norm(q) or 1)
                    mat = np.stack([np.frombuffer(r["embedding"], dtype=np.float32) for r in rows])
                    if mat.shape[1] == q.shape[0]:
                        sims = mat @ q
                        for rank, idx in enumerate(np.argsort(-sims)[: k * 4]):
                            r = rows[int(idx)]
                            ranked[r["id"]] = {**{kk: r[kk] for kk in ("id", "doc_id", "chunk_index", "text", "title", "source")},
                                               "similarity": round(float(sims[idx]), 3)}
                            scores[r["id"]] = scores.get(r["id"], 0) + 1 / (rrf_k + rank)
        # 2) BM25
        for rank, r in enumerate(self.store.kb_fts(query, limit=k * 4)):
            ranked.setdefault(r["id"], {kk: r[kk] for kk in ("id", "doc_id", "chunk_index", "text", "title", "source")})
            scores[r["id"]] = scores.get(r["id"], 0) + 1 / (rrf_k + rank)

        best = sorted(scores, key=lambda i: -scores[i])[:k]
        terms = query_terms(query)
        out = []
        for i in best:
            r = {**ranked[i], "score": round(scores[i], 4)}
            r["coverage"] = term_coverage(terms, r["text"] + " " + r.get("title", ""))
            out.append(r)
        return out
