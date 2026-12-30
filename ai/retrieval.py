"""Search original source rows, never the dashboard's merged records."""
from dataclasses import dataclass
from urllib.parse import urlsplit

import numpy as np
import pandas as pd

from ai.embeddings import normalized_vectors, EmbeddingError


def clean(value, max_length):
    if value is None or not pd.api.types.is_scalar(value) or pd.isna(value):
        return ""
    return " ".join(str(value).split())[:max_length]


def safe_url(value):
    value = clean(value, 2000)
    try:
        url = urlsplit(value)
        if url.scheme in {"http", "https"} and url.hostname and not url.username and not url.password:
            if not any(c.isspace() for c in value):
                return value
    except ValueError:
        pass
    return ""


@dataclass(frozen=True)
class Evidence:
    id: str
    source: str
    kind: str
    country: str
    event_date: str
    category: str
    title: str
    summary: str
    url: str
    similarity: float = 0.0

    def prompt_dict(self):
        # Exclude original links and direct coordinates; source links stay local.
        return {
            "id": self.id, "source": self.source, "kind": self.kind,
            "country": self.country, "date": self.event_date,
            "category": self.category, "title": self.title, "summary": self.summary,
        }

    def embedding_text(self):
        return "\n".join([
            self.title, self.summary, self.country, self.category,
            self.source, self.kind,
        ])


def evidence_from_frame(frame):
    result = []
    seen = set()
    for row in frame.to_dict("records"):
        record_id = clean(row.get("id"), 160)
        if not record_id or record_id in seen:
            continue
        title = clean(row.get("title"), 300)
        summary = clean(row.get("summary"), 1000)
        if not title and not summary:
            continue
        seen.add(record_id)
        date = clean(row.get("event_date"), 10)
        result.append(Evidence(
            record_id, clean(row.get("source"), 100), clean(row.get("kind"), 30),
            clean(row.get("country"), 120), date, clean(row.get("type"), 100),
            title, summary, safe_url(row.get("url")),
        ))
    return result


class SemanticRetriever:
    def __init__(self, evidence, cache, min_similarity=0.35):
        self.evidence = evidence
        self.cache = cache
        self.min_similarity = min_similarity

    def index(self):
        return self.cache.vectors([item.embedding_text() for item in self.evidence])

    def search(self, question, limit=8):
        if not self.evidence:
            return []
        query = normalized_vectors(self.cache.provider.embed([question]), 1)[0]
        matrix = self.index()
        if matrix.shape[1] != query.shape[0]:
            raise EmbeddingError("Query and index dimensions differ. Rebuild the AI cache.")
        scores = matrix @ query
        ids = np.argsort(-scores, kind="stable")
        from dataclasses import replace
        return [
            replace(self.evidence[int(i)], similarity=float(scores[i]))
            for i in ids[:limit] if scores[i] >= self.min_similarity
        ]
