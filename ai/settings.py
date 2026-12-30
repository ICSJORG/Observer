"""Local Ollama configuration for Observer AI."""

import os

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:

    chat_model: str
    embed_model: str
    ollama_url: str
    index_path: Path
    timeout: int
    batch_size: int
    top_k: int
    min_similarity: float

    @classmethod
    def from_env(cls):

        url = os.getenv(
            "OLLAMA_BASE_URL",
            "http://127.0.0.1:11434"
        ).rstrip("/")

        parsed = urlsplit(url)

        if (
            parsed.scheme not in {"http", "https"}
            or parsed.hostname not in {
                "localhost", "127.0.0.1", "::1"
            }
            or parsed.username
            or parsed.password
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "OLLAMA_BASE_URL must be a local HTTP(S) origin."
            )

        chat_model = os.getenv(
            "OBSERVER_AI_CHAT_MODEL",
            "qwen2.5:3b"
        )

        embed_model = os.getenv(
            "OBSERVER_AI_EMBED_MODEL",
            "bge-m3"
        )

        if not chat_model.strip() or not embed_model.strip():
            raise ValueError("Configure both Ollama models.")

        for model in (chat_model, embed_model):

            if model.lower().endswith(("-cloud", ":cloud")):
                raise ValueError(
                    "Only local Ollama models are supported."
                )

        default_path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "observer_ai.sqlite3"
        )

        timeout = int(
            os.getenv("OBSERVER_AI_TIMEOUT", "600")
        )

        batch = int(
            os.getenv("OBSERVER_AI_BATCH_SIZE", "4")
        )

        top = int(
            os.getenv("OBSERVER_AI_TOP_K", "4")
        )

        similarity = float(
            os.getenv("OBSERVER_AI_MIN_SIMILARITY", "0.35")
        )

        if not (
            1 <= timeout <= 3600
            and 1 <= batch <= 128
            and 1 <= top <= 12
            and 0 <= similarity <= 1
        ):
            raise ValueError(
                "Invalid Observer AI configuration."
            )

        return cls(
            chat_model=chat_model,
            embed_model=embed_model,
            ollama_url=url,
            index_path=Path(
                os.getenv(
                    "OBSERVER_AI_INDEX",
                    str(default_path)
                )
            ).expanduser(),
            timeout=timeout,
            batch_size=batch,
            top_k=top,
            min_similarity=similarity
        )