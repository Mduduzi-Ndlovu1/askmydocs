"""Hybrid retrieval: BM25 (lexical) + TF-IDF vector cosine, fused with RRF."""
import math
import re
from collections import Counter

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "else", "for", "of", "to", "in", "on",
    "at", "by", "from", "with", "about", "as", "is", "are", "was", "were", "be", "been", "being",
    "do", "does", "did", "doing", "have", "has", "had", "having", "i", "you", "he", "she", "it",
    "we", "they", "them", "his", "her", "its", "our", "your", "their", "this", "that", "these",
    "those", "what", "which", "who", "whom", "whose", "when", "where", "why", "how", "can",
    "could", "should", "would", "will", "shall", "may", "might", "must", "not", "no", "yes",
    "than", "too", "very", "so", "such", "there", "here", "into", "over", "under", "again",
    "further", "once", "any", "all", "both", "each", "few", "more", "most", "other", "some",
    "only", "own", "same", "just", "also", "me", "my", "mine", "us", "am", "per", "does",
    "tell", "give", "list", "according", "please",
}

# Words that identify the corpus product rather than the question topic.
GENERIC_TERMS = {"novadesk"}

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9\-']*[a-z0-9]|[a-z0-9]")


def tokenize(text: str) -> list[str]:
    out = []
    for raw in TOKEN_RE.findall(str(text).lower()):
        tok = raw.strip("'-")
        if tok.endswith("'s"):
            tok = tok[:-2]
        if tok:
            out.append(tok)
    return out


def content_tokens(text: str) -> list[str]:
    return [t for t in tokenize(text) if t not in STOPWORDS and t not in GENERIC_TERMS]


def stem(token: str) -> str:
    """Very light stemmer used only for query-term coverage matching."""
    t = token.lower()
    if len(t) > 4 and t.endswith("ies"):
        return t[:-3] + "y"
    for suffix in ("ing", "ed", "es", "s"):
        if len(t) > len(suffix) + 2 and t.endswith(suffix):
            return t[: -len(suffix)]
    return t


class BM25:
    """Okapi BM25 over an in-memory list of documents."""

    def __init__(self, documents: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [tokenize(d) for d in documents]
        self.n = len(self.docs)
        self.avgdl = (sum(len(d) for d in self.docs) / self.n) if self.n else 0.0
        self.tfs = [Counter(d) for d in self.docs]
        df = Counter()
        for d in self.docs:
            for term in set(d):
                df[term] += 1
        self.idf = {
            term: math.log(1 + (self.n - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def scores(self, query: str) -> list[float]:
        q_tokens = tokenize(query)
        out = []
        for tf, doc in zip(self.tfs, self.docs):
            dl = len(doc) or 1
            score = 0.0
            for term in q_tokens:
                if term not in tf:
                    continue
                f = tf[term]
                idf = self.idf.get(term, 0.0)
                score += idf * (f * (self.k1 + 1)) / (f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
            out.append(score)
        return out


class TfidfVectors:
    """Sparse TF-IDF vectors with cosine similarity (no external embedding service)."""

    def __init__(self, documents: list[str]):
        self.doc_tokens = [tokenize(d) for d in documents]
        self.n = len(self.doc_tokens)
        df = Counter()
        for toks in self.doc_tokens:
            for term in set(toks):
                df[term] += 1
        self.idf = {term: math.log((1 + self.n) / (1 + freq)) + 1.0 for term, freq in df.items()}
        self.vocab = set(df)
        self.vectors = [self._vectorize(t) for t in self.doc_tokens]
        self.norms = [math.sqrt(sum(v * v for v in vec.values())) or 1.0 for vec in self.vectors]
        for vec, norm in zip(self.vectors, self.norms):
            for k in list(vec):
                vec[k] /= norm
        self._norms = self.norms

    def _vectorize(self, tokens: list[str]) -> dict[str, float]:
        counts = Counter(tokens)
        total = sum(counts.values()) or 1
        vec = {}
        for term, cnt in counts.items():
            if term not in self.idf:
                continue
            vec[term] = (1 + math.log(cnt)) * self.idf[term] / total
        return vec

    def scores(self, query: str) -> list[float]:
        qvec = self._vectorize([t for t in tokenize(query) if t in self.vocab])
        qnorm = math.sqrt(sum(v * v for v in qvec.values())) or 1.0
        out = []
        for vec in self.vectors:
            dot = sum(weight * vec.get(term, 0.0) for term, weight in qvec.items())
            out.append(dot / qnorm)
        return out


class HybridRetriever:
    """BM25 + TF-IDF vector retrieval fused with Reciprocal Rank Fusion."""

    def __init__(self, chunks: list[dict], rrf_k: int = 60):
        self.chunks = chunks
        self.rrf_k = rrf_k
        texts = [f"{c.get('doc_title', '')} {c.get('section', '')}\n{c.get('text', '')}" for c in chunks]
        self.bm25 = BM25(texts)
        self.tfidf = TfidfVectors(texts)

    def search(self, query: str, top_k: int = 5) -> dict:
        if not self.chunks:
            return {"results": [], "coverage": 0.0, "top_bm25": 0.0, "top_tfidf": 0.0}
        bm25 = self.bm25.scores(query)
        tfidf = self.tfidf.scores(query)
        fused = [0.0] * len(self.chunks)
        for scores in (bm25, tfidf):
            ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
            for rank, idx in enumerate(ranked):
                if scores[idx] <= 0:
                    break
                fused[idx] += 1.0 / (self.rrf_k + rank + 1)
        order = sorted(range(len(self.chunks)), key=lambda i: fused[i], reverse=True)[:top_k]
        results = []
        for idx in order:
            if fused[idx] <= 0:
                continue
            c = self.chunks[idx]
            results.append({
                "chunk_id": c.get("chunk_id", f"c{idx}"),
                "doc_id": c.get("doc_id", ""),
                "doc_title": c.get("doc_title", ""),
                "filename": c.get("filename", ""),
                "section": c.get("section", ""),
                "text": c.get("text", ""),
                "score": round(fused[idx], 5),
                "bm25": round(bm25[idx], 4),
                "tfidf": round(tfidf[idx], 4),
            })
        # Query-term coverage in the retrieved context (excluding generic product name).
        q_terms = {stem(t) for t in content_tokens(query)}
        ctx_terms = set()
        for r in results:
            ctx_terms.update(stem(t) for t in tokenize(r["text"]))
        coverage = (len(q_terms & ctx_terms) / len(q_terms)) if q_terms else 0.0
        return {
            "results": results,
            "coverage": round(coverage, 3),
            "top_bm25": round(max(bm25), 4) if bm25 else 0.0,
            "top_tfidf": round(max(tfidf), 4) if tfidf else 0.0,
        }
