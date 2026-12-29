"""Hybrid retrieval from scratch: BM25 + TF-IDF cosine, RRF merge, synonym expansion, rerank, citations.

No embeddings API needed. The VectorBackend Protocol is swappable: replace
TfidfIndex with a pgvector/neural-embedding backend behind the same search() contract.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Protocol

from .guardrails import screen_document_chunk

STOP: set[str] = set(
    "the a an and or of to in for on with is are be by at from as it this that "
    "how what why when where which who does do can should into about their our your".split()
)

SYNONYMS: dict[str, list[str]] = {
    "bev": ["battery", "electric", "van"],
    "bevs": ["battery", "electric", "van"],
    "ev": ["electric", "van", "battery"],
    "evs": ["electric", "van", "battery"],
    "h2": ["hydrogen", "truck", "refuelling"],
    "fcev": ["hydrogen", "truck", "fuel"],
    "rop": ["reorder", "point", "safety", "stock"],
    "eoq": ["economic", "order", "quantity", "inventory"],
    "co2": ["carbon", "emission", "freight"],
    "co2e": ["carbon", "emission", "tonne"],
    "ghg": ["carbon", "emission", "greenhouse"],
    "tco": ["total", "cost", "ownership"],
    "vrp": ["vehicle", "routing", "route"],
    "mape": ["forecast", "accuracy", "bias"],
    "intermodal": ["multimodal", "corridor", "rail"],
    "modal": ["multimodal", "corridor", "rail"],
    "reefer": ["cold", "chain", "temperature", "refrigeration"],
    "perishable": ["cold", "chain", "temperature", "spoilage"],
    "pharma": ["cold", "chain", "temperature"],
    "chilled": ["cold", "chain", "temperature"],
    "picking": ["pick", "slotting", "warehouse"],
    "resilience": ["risk", "supplier", "disruption", "dual"],
    "refueling": ["refuelling", "hydrogen", "station"],
    "kilometers": ["kilometre", "route"],
    "kilometres": ["kilometre", "route"],
}


def _stem(token: str) -> str:
    if len(token) > 5 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("es") and not token.endswith(("ses", "oes")):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    return [
        _stem(t)
        for t in re.findall(r"[a-z0-9]+", text.lower())
        if t not in STOP and len(t) > 1
    ]


def expand_query_tokens(query: str) -> tuple[list[str], dict[str, float]]:
    """Return (all_tokens, weights) with original tokens weighted 1.0 and synonyms 0.45."""
    raw = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if t not in STOP and len(t) > 1]
    weights: dict[str, float] = {}
    ordered: list[str] = []
    for t in raw:
        st = _stem(t)
        if st not in weights:
            weights[st] = 1.0
            ordered.append(st)
        for syn in SYNONYMS.get(t, []) + SYNONYMS.get(st, []):
            syn_st = _stem(syn)
            if syn_st not in weights:
                weights[syn_st] = 0.70
                ordered.append(syn_st)
    return ordered, weights


@dataclass
class Chunk:
    doc_id: str
    title: str
    text: str
    source: str = "synthetic sample"
    section: str = ""
    chunk_index: int = 0

    @property
    def citation(self) -> str:
        sec = f" § {self.section}" if self.section and self.section != self.title else ""
        return f"[{self.doc_id}#{self.chunk_index}] {self.title}{sec} ({self.source})"


def chunk_document(
    doc_id: str,
    title: str,
    text: str,
    source: str = "synthetic sample",
    max_chars: int = 650,
    overlap_sentences: int = 1,
) -> list[Chunk]:
    """Section-aware overlapping chunker preserving headings for citation traceability."""
    chunks: list[Chunk] = []
    buf: list[str] = []
    section = title
    idx = 0

    def flush() -> None:
        nonlocal idx, buf
        if not buf:
            return
        chunk_text = " ".join(buf).strip()
        if chunk_text:
            chunks.append(Chunk(doc_id, title, chunk_text, source, section=section, chunk_index=idx))
            idx += 1
        if overlap_sentences > 0 and chunk_text:
            sents = re.split(r"(?<=[.!?])\s+", chunk_text)
            buf = sents[-overlap_sentences:] if len(sents) > 1 else []
        else:
            buf = []

    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if para.startswith("#"):
            if buf:
                flush()
            section = para.lstrip("# ").strip()
            buf = [section]
        else:
            buf.append(para)
        if sum(len(b) for b in buf) > max_chars:
            flush()
    if buf:
        chunk_text = " ".join(buf).strip()
        if chunk_text and (not chunks or chunk_text != chunks[-1].text):
            chunks.append(Chunk(doc_id, title, chunk_text, source, section=section, chunk_index=idx))
    return chunks


class VectorBackend(Protocol):
    """Swappable vector search contract (replace TfidfIndex with pgvector/embeddings)."""

    def search(self, query: str, k: int = 10) -> list[tuple[int, float]]: ...


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks, self.k1, self.b = chunks, k1, b
        self.tf = [Counter(tokenize(f"{c.title} {c.text}")) for c in chunks]
        self.len = [sum(t.values()) or 1 for t in self.tf]
        self.avglen = sum(self.len) / max(len(self.len), 1)
        df: Counter[str] = Counter()
        for t in self.tf:
            df.update(t.keys())
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def search(self, query: str, k: int = 10) -> list[tuple[int, float]]:
        tokens, weights = expand_query_tokens(query)
        scores: defaultdict[int, float] = defaultdict(float)
        for i, tf in enumerate(self.tf):
            for term in tokens:
                if term in tf:
                    f = tf[term]
                    w = weights.get(term, 1.0)
                    scores[i] += (
                        w
                        * self.idf.get(term, 0.0)
                        * f
                        * (self.k1 + 1)
                        / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avglen))
                    )
        return sorted(scores.items(), key=lambda x: -x[1])[:k]


class TfidfIndex:
    """Vector-space index: TF-IDF vectors + cosine similarity, from scratch."""

    def __init__(self, chunks: list[Chunk]) -> None:
        self.chunks = chunks
        docs = [Counter(tokenize(f"{c.title} {c.text}")) for c in chunks]
        df: Counter[str] = Counter()
        for d in docs:
            df.update(d.keys())
        n = len(chunks)
        self.idf = {t: math.log((n + 1) / (d + 1)) + 1.0 for t, d in df.items()}
        self.vecs = [self._vec(d) for d in docs]

    def _vec(self, counts: Counter[str] | dict[str, float]) -> dict[str, float]:
        v = {t: (1.0 + math.log(c)) * self.idf.get(t, 1.0) for t, c in counts.items() if c > 0}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    def search(self, query: str, k: int = 10) -> list[tuple[int, float]]:
        tokens, weights = expand_query_tokens(query)
        weighted_counts = {t: weights.get(t, 1.0) for t in tokens}
        qv = self._vec(weighted_counts)
        scored = [
            (i, sum(qv.get(t, 0.0) * v.get(t, 0.0) for t in qv))
            for i, v in enumerate(self.vecs)
        ]
        return sorted([s for s in scored if s[1] > 0], key=lambda x: -x[1])[:k]


class HybridRetriever:
    """Reciprocal-rank fusion of BM25 + VectorBackend, indirect-injection screen, rerank & citations."""

    def __init__(self, chunks: list[Chunk], vector_backend: VectorBackend | None = None) -> None:
        self.chunks = chunks
        self.bm25 = BM25Index(chunks)
        self.tfidf: VectorBackend = vector_backend or TfidfIndex(chunks)
        self._chunk_tokens = [set(tokenize(f"{c.title} {c.text}")) for c in chunks]
        self._title_tokens = [set(tokenize(c.title)) for c in chunks]

    def search(self, query: str, k: int = 4) -> list[dict]:
        fused: defaultdict[int, float] = defaultdict(float)
        for rank, (i, _) in enumerate(self.bm25.search(query, 20)):
            fused[i] += 1.0 / (60 + rank)
        for rank, (i, _) in enumerate(self.tfidf.search(query, 20)):
            fused[i] += 1.0 / (60 + rank)

        expanded_tokens, weights = expand_query_tokens(query)
        orig_tokens = {t for t, w in weights.items() if w >= 1.0}
        exp_set = set(expanded_tokens)
        reranked = []
        for i, score in fused.items():
            doc_toks = self._chunk_tokens[i]
            matched_orig = len(orig_tokens & doc_toks)
            matched_exp = len(exp_set & doc_toks)
            title_hits = len(exp_set & self._title_tokens[i])
            denom = max(len(orig_tokens), 1)
            overlap = min(1.0, (matched_orig + 0.6 * (matched_exp - matched_orig)) / denom)
            boost = 0.012 * overlap + 0.004 * min(title_hits, 3)
            reranked.append((i, score + boost, overlap, matched_exp))
        reranked.sort(key=lambda x: -x[1])
        return [
            {
                "chunk": self.chunks[i],
                "score": round(s, 5),
                "overlap": round(o, 3),
                "matched": m,
            }
            for i, s, o, m in reranked[:k]
        ]

    def answer(self, query: str, k: int = 3, min_overlap: float = 0.25) -> dict:
        """Extractive grounded answer with citations, indirect-injection guard and calibrated refusal."""
        raw_hits = [
            h for h in self.search(query, k + 2) if h["overlap"] >= min_overlap or h["matched"] >= 3
        ]
        safe_hits = []
        filtered_chunks = 0
        for h in raw_hits:
            safe, _ = screen_document_chunk(h["chunk"].text)
            if not safe:
                filtered_chunks += 1
                continue
            safe_hits.append(h)
            if len(safe_hits) >= k:
                break

        if not safe_hits:
            return {
                "answer": "I do not have enough evidence in the sample documents to answer that.",
                "citations": [],
                "refused": True,
                "filtered_chunks": filtered_chunks,
                "hits": [],
            }

        expanded_tokens, _ = expand_query_tokens(query)
        qterms = set(expanded_tokens)
        parts: list[str] = []
        cites: list[str] = []
        hits_meta: list[dict] = []
        seen_sentences: set[str] = set()

        for h in safe_hits:
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", h["chunk"].text) if s.strip()]
            best = max(sentences, key=lambda s: len(qterms & set(tokenize(s))))
            if best not in seen_sentences:
                seen_sentences.add(best)
                parts.append(best)
            cites.append(h["chunk"].citation)
            hits_meta.append(
                {
                    "doc_id": h["chunk"].doc_id,
                    "chunk_index": h["chunk"].chunk_index,
                    "score": h["score"],
                    "overlap": h["overlap"],
                    "excerpt": best,
                }
            )

        return {
            "answer": " ".join(parts),
            "citations": cites,
            "refused": False,
            "filtered_chunks": filtered_chunks,
            "hits": hits_meta,
        }


def recall_at_k(retrieved_doc_ids: list[str], expected_doc_id: str, k: int = 3) -> float:
    return 1.0 if expected_doc_id in retrieved_doc_ids[:k] else 0.0


def mrr_at_k(retrieved_doc_ids: list[str], expected_doc_id: str, k: int = 3) -> float:
    seen: list[str] = []
    for d in retrieved_doc_ids:
        if d not in seen:
            seen.append(d)
    for rank, d in enumerate(seen[:k], start=1):
        if d == expected_doc_id:
            return round(1.0 / rank, 4)
    return 0.0


def ndcg_at_k(retrieved_doc_ids: list[str], expected_doc_id: str, k: int = 3) -> float:
    seen: list[str] = []
    for d in retrieved_doc_ids:
        if d not in seen:
            seen.append(d)
    for rank, d in enumerate(seen[:k], start=1):
        if d == expected_doc_id:
            return round(1.0 / math.log2(rank + 1), 4)
    return 0.0
