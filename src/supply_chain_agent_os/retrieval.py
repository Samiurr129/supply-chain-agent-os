"""Hybrid retrieval from scratch: BM25 + TF-IDF cosine, RRF merge, rerank, citations.

No embeddings API needed. The Retriever interface is swappable: replace
TfidfIndex with a pgvector/vector-DB index behind the same search() contract.
"""
import math, re
from collections import Counter, defaultdict
from dataclasses import dataclass

STOP = set("the a an and or of to in for on with is are be by at from as it this that".split())
def _stem(t):
    return t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t
def tokenize(text):
    return [_stem(t) for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 1]

@dataclass
class Chunk:
    doc_id: str; title: str; text: str; source: str
    @property
    def citation(self): return f"[{self.doc_id}] {self.title} ({self.source})"

def chunk_document(doc_id, title, text, source="synthetic sample"):
    chunks, buf = [], []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para: continue
        if para.startswith("#") and buf:
            chunks.append(Chunk(doc_id, title, " ".join(buf), source)); buf = [para.lstrip("# ")]
        else:
            buf.append(para)
        if sum(len(b) for b in buf) > 600:
            chunks.append(Chunk(doc_id, title, " ".join(buf), source)); buf = []
    if buf: chunks.append(Chunk(doc_id, title, " ".join(buf), source))
    return chunks

class BM25Index:
    def __init__(self, chunks, k1=1.5, b=0.75):
        self.chunks, self.k1, self.b = chunks, k1, b
        self.tf = [Counter(tokenize(c.text)) for c in chunks]
        self.len = [sum(t.values()) or 1 for t in self.tf]
        self.avglen = sum(self.len)/max(len(self.len),1)
        df = Counter()
        for t in self.tf: df.update(t.keys())
        n = len(chunks)
        self.idf = {t: math.log(1 + (n-d+0.5)/(d+0.5)) for t,d in df.items()}
    def search(self, query, k=10):
        q = tokenize(query); scores = defaultdict(float)
        for i, tf in enumerate(self.tf):
            for term in q:
                if term in tf:
                    f = tf[term]
                    scores[i] += self.idf.get(term,0) * f*(self.k1+1) / (f + self.k1*(1-self.b+self.b*self.len[i]/self.avglen))
        return sorted(scores.items(), key=lambda x:-x[1])[:k]

class TfidfIndex:
    """Vector-space index: TF-IDF vectors + cosine similarity, from scratch."""
    def __init__(self, chunks):
        self.chunks = chunks
        docs = [Counter(tokenize(c.text)) for c in chunks]
        df = Counter()
        for d in docs: df.update(d.keys())
        n = len(chunks)
        self.idf = {t: math.log((n+1)/(d+1))+1 for t,d in df.items()}
        self.vecs = [self._vec(d) for d in docs]
    def _vec(self, counts):
        v = {t:(1+math.log(c))*self.idf.get(t,1.0) for t,c in counts.items()}
        norm = math.sqrt(sum(x*x for x in v.values())) or 1.0
        return {t:x/norm for t,x in v.items()}
    def search(self, query, k=10):
        qv = self._vec(Counter(tokenize(query)))
        scored = [(i, sum(qv.get(t,0)*v.get(t,0) for t in qv)) for i,v in enumerate(self.vecs)]
        return sorted([s for s in scored if s[1]>0], key=lambda x:-x[1])[:k]

class HybridRetriever:
    """Reciprocal-rank fusion of BM25 + TF-IDF, then term-overlap rerank."""
    def __init__(self, chunks):
        self.chunks = chunks
        self.bm25 = BM25Index(chunks); self.tfidf = TfidfIndex(chunks)
    def search(self, query, k=4):
        fused = defaultdict(float)
        for rank,(i,_) in enumerate(self.bm25.search(query, 20)):
            fused[i] += 1.0/(60+rank)
        for rank,(i,_) in enumerate(self.tfidf.search(query, 20)):
            fused[i] += 1.0/(60+rank)
        qterms = set(tokenize(query))
        reranked = []
        for i, score in fused.items():
            matched = len(qterms & set(tokenize(self.chunks[i].text)))
            overlap = matched / max(len(qterms),1)
            reranked.append((i, score + 0.01*overlap, overlap, matched))
        reranked.sort(key=lambda x:-x[1])
        return [{"chunk": self.chunks[i], "score": round(s,5), "overlap": round(o,3), "matched": m}
                for i,s,o,m in reranked[:k]]
    def answer(self, query, k=3, min_overlap=0.25):
        """Extractive grounded answer with citations; refuses on weak evidence."""
        hits = [h for h in self.search(query, k) if h["overlap"] >= min_overlap or h["matched"] >= 4]
        if not hits:
            return {"answer": "I do not have enough evidence in the sample documents to answer that.",
                    "citations": [], "refused": True, "hits": []}
        parts, cites = [], []
        for h in hits:
            sentences = re.split(r"(?<=[.!?])\s+", h["chunk"].text)
            qterms = set(tokenize(query))
            best = max(sentences, key=lambda s: len(qterms & set(tokenize(s))))
            parts.append(best.strip()); cites.append(h["chunk"].citation)
        return {"answer": " ".join(parts), "citations": cites, "refused": False,
                "hits": [{"doc_id":h["chunk"].doc_id,"score":h["score"],"overlap":h["overlap"]} for h in hits]}
