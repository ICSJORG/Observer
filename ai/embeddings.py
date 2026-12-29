"""Incremental, local SQLite vector cache. Cache keys include model and content."""
import hashlib
import sqlite3
from contextlib import closing

import numpy as np


class EmbeddingError(RuntimeError):
    pass


def normalized_vectors(values, expected):
    try:
        matrix = np.asarray(values, dtype=np.float32)
    except (TypeError, ValueError, OverflowError):
        raise EmbeddingError("Invalid embedding format.") from None
    if matrix.ndim != 2 or matrix.shape[0] != expected or not matrix.shape[1]:
        raise EmbeddingError("Unexpected embedding dimensions.")
    norms = np.linalg.norm(matrix, axis=1)
    if not np.isfinite(matrix).all() or not np.isfinite(norms).all() or (norms == 0).any():
        raise EmbeddingError("Embeddings contain invalid or zero vectors.")
    return matrix / norms[:, None]


class EmbeddingCache:
    def __init__(self, path, provider, batch_size=16):
        self.path = path
        self.provider = provider
        self.batch_size = batch_size

    def _open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=30)
        conn.execute("""CREATE TABLE IF NOT EXISTS embeddings (
            model_key TEXT NOT NULL, content_hash TEXT NOT NULL,
            vector BLOB NOT NULL,
            PRIMARY KEY (model_key, content_hash)
        )""")
        conn.commit()
        return conn

    def vectors(self, texts):
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        hashes = [hashlib.sha256(text.encode("utf-8")).hexdigest() for text in texts]
        unique = dict(zip(hashes, texts))
        saved = {}
        with closing(self._open()) as conn:
            # SQLite parameter limits are respected; only load relevant vectors.
            keys = list(unique)
            for i in range(0, len(keys), 500):
                subset = keys[i:i+500]
                placeholders = ",".join("?" for _ in subset)
                rows = conn.execute(
                    f"SELECT content_hash, vector FROM embeddings WHERE model_key=? AND content_hash IN ({placeholders})",
                    (self.provider.key, *subset),
                )
                for key, blob in rows:
                    try:
                        vector = np.frombuffer(blob, dtype="<f4")
                        if len(vector) and np.isfinite(vector).all() and np.linalg.norm(vector) > 0:
                            saved[key] = vector
                    except (ValueError, TypeError):
                        pass
            missing = [key for key in unique if key not in saved]
            for i in range(0, len(missing), self.batch_size):
                batch = missing[i:i+self.batch_size]
                values = normalized_vectors(self.provider.embed([unique[key] for key in batch]), len(batch))
                with conn:
                    conn.executemany("INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?)", [
                        (self.provider.key, key, vector.astype("<f4").tobytes())
                        for key, vector in zip(batch, values)
                    ])
                saved.update(zip(batch, values))
        try:
            return normalized_vectors([saved[key] for key in hashes], len(hashes))
        except EmbeddingError:
            raise EmbeddingError("Cached model dimensions differ. Delete the AI cache and rebuild.") from None
