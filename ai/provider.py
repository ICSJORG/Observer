"""Local Ollama REST API integration."""

import json

from typing import Protocol
from urllib.error import HTTPError, URLError

from urllib.request import (
    Request,
    build_opener,
    HTTPRedirectHandler,
    ProxyHandler
)

from ai.prompts import ANSWER_SCHEMA
from ai.settings import Settings


class ProviderError(RuntimeError):
    """AI provider communication error."""


class EmbeddingProvider(Protocol):

    key: str

    def embed(self, texts: list[str]) -> list[list[float]]:
        ...


class ChatProvider(Protocol):

    def generate(self, system: str, payload: str) -> dict:
        ...


class _NoRedirect(HTTPRedirectHandler):

    def redirect_request(
        self, req, fp, code, msg, headers, newurl
    ):
        return None


def _post(url, data, timeout):

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json"
    }

    request = Request(
        url,
        data=json.dumps(data).encode("utf-8"),
        headers=headers,
        method="POST"
    )

    opener = build_opener(
        ProxyHandler({}),
        _NoRedirect()
    )

    try:

        with opener.open(
            request,
            timeout=timeout
        ) as response:

            max_size = 32 * 1024 * 1024

            raw = response.read(max_size + 1)

            if len(raw) > max_size:
                raise ProviderError(
                    "Ollama response exceeded size limit."
                )

            value = json.loads(raw)

            if not isinstance(value, dict):
                raise ValueError(
                    "Expected JSON object."
                )

            return value

    except HTTPError as exc:

        raise ProviderError(
            f"Ollama returned HTTP {exc.code}."
        ) from None

    except TimeoutError:

        raise ProviderError(
            f"Ollama request timed out after "
            f"{timeout} seconds of socket timeout."
        ) from None

    except URLError as exc:

        if isinstance(exc.reason, TimeoutError):

            raise ProviderError(
                f"Ollama connection timed out. "
                f"Configured timeout: {timeout} seconds."
            ) from None

        raise ProviderError(
            f"Cannot connect to Ollama: "
            f"{type(exc.reason).__name__}."
        ) from None

    except OSError as exc:

        raise ProviderError(
            f"Ollama connection failed: "
            f"{type(exc).__name__}."
        ) from None

    except (ValueError, UnicodeError):

        raise ProviderError(
            "Ollama returned invalid JSON."
        ) from None


def _parse_object(value):

    try:

        obj = json.loads(value)

        if not isinstance(obj, dict):
            raise ValueError("Expected object.")

        return obj

    except (TypeError, ValueError):

        raise ProviderError(
            "Model did not return valid structured JSON."
        ) from None


class OllamaEmbedding:

    def __init__(self, settings: Settings):

        self.settings = settings

        self.key = (
            f"ollama:"
            f"{settings.ollama_url}:"
            f"{settings.embed_model}"
        )

    def embed(self, texts):

        data = _post(

            self.settings.ollama_url + "/api/embed",

            {
                "model": self.settings.embed_model,
                "input": texts,
                "truncate": False
            },

            self.settings.timeout
        )

        embeddings = data.get("embeddings")

        if not isinstance(embeddings, list):

            raise ProviderError(
                "Missing Ollama embeddings."
            )

        return embeddings


class OllamaChat:

    def __init__(self, settings: Settings):

        self.settings = settings

    def generate(self, system, payload):

        data = _post(

            self.settings.ollama_url + "/api/chat",

            {
                "model": self.settings.chat_model,

                "messages": [
                    {
                        "role": "system",
                        "content": system
                    },
                    {
                        "role": "user",
                        "content": payload
                    }
                ],

                "stream": False,

                "format": ANSWER_SCHEMA,

                "options": {
                    "temperature": 0,
                    "num_ctx": 8192,
                    "num_predict": 1400
                }
            },

            self.settings.timeout
        )

        try:

            if data.get("done_reason") == "length":

                raise ProviderError(
                    "The model reached its output limit."
                )

            return _parse_object(
                data["message"]["content"]
            )

        except (KeyError, TypeError):

            raise ProviderError(
                "Missing Ollama response message."
            ) from None


def embedding_provider(
    settings: Settings
) -> EmbeddingProvider:

    return OllamaEmbedding(settings)


def chat_provider(
    settings: Settings
) -> ChatProvider:

    return OllamaChat(settings)