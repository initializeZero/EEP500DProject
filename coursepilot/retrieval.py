"""Lightweight retrieval index: TF-IDF keyword scores, optionally blended with MiniLM embeddings."""
from __future__ import annotations

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .models import MaterialChunk

EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


class RetrievalIndex:
    def __init__(self, chunks: list[MaterialChunk], use_embeddings: bool = True, alpha: float = 0.5):
        if not chunks:
            raise ValueError("cannot index zero chunks")
        self.chunks = chunks
        self.by_id = {c.chunk_id: c for c in chunks}
        self.alpha = alpha  # weight of dense score when embeddings are available
        self.searches = 0   # retrieval searches served (shown as "Searches" in the Agent Lab)
        texts = [c.text for c in chunks]
        self.tfidf = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
        self.tfidf_matrix = self.tfidf.fit_transform(texts)
        self.encoder, self.emb = None, None
        if use_embeddings:
            try:
                from sentence_transformers import SentenceTransformer
                self.encoder = SentenceTransformer(EMBED_MODEL)
                self.emb = np.asarray(self.encoder.encode(texts, normalize_embeddings=True))
            except Exception:  # offline or not installed → keyword-only
                self.encoder, self.emb = None, None

    def search(self, query: str, k: int = 4, min_score: float = 0.05) -> list[tuple[MaterialChunk, float]]:
        self.searches += 1
        kw = (self.tfidf_matrix @ self.tfidf.transform([query]).T).toarray().ravel()
        score = kw
        if self.emb is not None:
            q = np.asarray(self.encoder.encode([query], normalize_embeddings=True))[0]
            score = (1 - self.alpha) * kw + self.alpha * (self.emb @ q)
        order = np.argsort(-score)[:k]
        return [(self.chunks[i], float(score[i])) for i in order if score[i] >= min_score]

    def get(self, chunk_ids: list[str]) -> list[MaterialChunk]:
        return [self.by_id[c] for c in chunk_ids if c in self.by_id]


class MeteredIndex:
    """A view of an index with its own search counter, so parallel replays can each count their searches."""

    def __init__(self, index: RetrievalIndex):
        self._index = index
        self.searches = 0

    def search(self, query: str, k: int = 4, min_score: float = 0.05):
        self.searches += 1
        return self._index.search(query, k=k, min_score=min_score)

    def __getattr__(self, name):
        return getattr(self._index, name)
