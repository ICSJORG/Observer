"""Offline regression tests. No real API key, network or incident dataset."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from ai.analytics import filter_scope, summarize_scope
from ai.assistant import ObserverAssistant, InvalidAnswer, validate_answer
from ai.embeddings import EmbeddingCache, EmbeddingError, normalized_vectors
from ai.provider import OllamaChat, OllamaEmbedding, ProviderError, chat_provider, embedding_provider
from ai.retrieval import evidence_from_frame, SemanticRetriever, safe_url
from ai.settings import Settings


class FakeEmbed:
    key = "test:model"

    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(list(texts))
        return [[1., 0.] if "censorship" in text.lower() else [0., 1.] for text in texts]


class FakeChat:
    def __init__(self):
        self.calls = 0

    def generate(self, system, payload):
        self.calls += 1
        data = json.loads(payload)
        return {"insufficient_evidence": False, "claims": [
            {"text": "The example refers to censorship.", "citations": [data["evidence"][0]["id"]]}
        ]}


def fixture():
    return pd.DataFrame([
        {"id": "test-a", "source": "TEST", "kind": "article", "country": "Exampleland",
         "type": "Censorship", "title": "Censorship report", "summary": "Synthetic source text.",
         "year": 2025, "event_date": "2025-01-01", "url": "https://example.org/a"},
        {"id": "test-b", "source": "OTHER", "kind": "incident", "country": "Exampleland",
         "type": "Digital", "title": "Digital rights report", "summary": "Synthetic source text.",
         "year": 2025, "event_date": "2025-01-02", "url": "https://example.org/b"},
    ])


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.provider = FakeEmbed()
        self.cache = EmbeddingCache(Path(self.temp.name) / "index.sqlite3", self.provider)
        self.docs = evidence_from_frame(fixture())
        self.retriever = SemanticRetriever(self.docs, self.cache, 0.5)

    def test_semantic_order(self):
        result = self.retriever.search("censorship")
        self.assertEqual([x.id for x in result], ["test-a"])

    def test_cache_reuses_vectors(self):
        self.retriever.index()
        self.retriever.index()
        self.assertEqual(len(self.provider.calls), 1)

    def test_cache_invalidates_changed_content(self):
        self.cache.vectors(["censorship"])
        self.cache.vectors(["censorship changed"])
        self.assertEqual(len(self.provider.calls), 2)

    def test_cache_uses_distinct_models(self):
        self.cache.vectors(["censorship"])
        different = FakeEmbed()
        different.key = "test:new-model"
        EmbeddingCache(self.cache.path, different).vectors(["censorship"])
        self.assertEqual(len(different.calls), 1)

    def test_invalid_vectors(self):
        for values in [[[0, 0]], [[float("inf"), 1]], [[1, 2], [3, 4]]]:
            with self.assertRaises(EmbeddingError):
                normalized_vectors(values, 1)

    def test_cited_answer(self):
        answer = ObserverAssistant(FakeChat(), self.retriever).ask("censorship")
        self.assertEqual(answer.claims[0].citations, ("test-a",))
        self.assertEqual(answer.sources[0].url, "https://example.org/a")

    def test_missing_evidence(self):
        chat = FakeChat()
        empty = SemanticRetriever([], self.cache)
        answer = ObserverAssistant(chat, empty).ask("censorship")
        self.assertTrue(answer.insufficient_evidence)
        self.assertEqual(chat.calls, 0)
        self.assertEqual(self.provider.calls, [])

    def test_hallucinated_citation_rejected(self):
        raw = {"insufficient_evidence": False, "claims": [
            {"text": "Unfounded claim", "citations": ["invented"]}
        ]}
        with self.assertRaises(InvalidAnswer):
            validate_answer(raw, self.docs)

    def test_uncited_claim_rejected(self):
        raw = {"insufficient_evidence": False, "claims": [{"text": "Uncited", "citations": []}]}
        with self.assertRaises(InvalidAnswer):
            validate_answer(raw, self.docs)

    def test_malformed_citation_rejected(self):
        raw = {"insufficient_evidence": False, "claims": [
            {"text": "Example", "citations": [{}]}
        ]}
        with self.assertRaises(InvalidAnswer):
            validate_answer(raw, self.docs)

    def test_empty_claims_rejected(self):
        with self.assertRaises(InvalidAnswer):
            validate_answer({"insufficient_evidence": False, "claims": []}, self.docs)

    def test_scope_and_counts(self):
        selected = filter_scope(fixture(), kinds=["article"])
        self.assertEqual(len(selected), 1)
        self.assertEqual(summarize_scope(selected).iloc[0]["records"], 1)

    def test_year_scope(self):
        self.assertEqual(len(filter_scope(fixture(), years=(2025, 2025))), 2)
        self.assertTrue(filter_scope(fixture(), years=(2020, 2021)).empty)

    def test_unsafe_links(self):
        for link in ("javascript:alert(1)", "https://user:pass@example.org", "file:///test"):
            self.assertEqual(safe_url(link), "")

    def test_blank_question(self):
        with self.assertRaises(ValueError):
            ObserverAssistant(FakeChat(), self.retriever).ask(" ")


class ProviderTests(unittest.TestCase):

    def test_local_default(self):

        with patch.dict(os.environ, {}, clear=True):

            settings = Settings.from_env()

            self.assertEqual(
                settings.chat_model,
                "qwen2.5:3b"
            )

            self.assertEqual(
                settings.embed_model,
                "bge-m3"
            )

    def test_provider_factories(self):

        with patch.dict(os.environ, {}, clear=True):

            settings = Settings.from_env()

            self.assertIsInstance(
                chat_provider(settings),
                OllamaChat
            )

            self.assertIsInstance(
                embedding_provider(settings),
                OllamaEmbedding
            )

    def test_remote_ollama_rejected(self):

        env = {
            "OLLAMA_BASE_URL": "https://example.org"
        }

        with patch.dict(os.environ, env, clear=True):

            with self.assertRaises(ValueError):

                Settings.from_env()

    def test_cloud_model_rejected(self):

        env = {
            "OBSERVER_AI_CHAT_MODEL": "model:cloud"
        }

        with patch.dict(os.environ, env, clear=True):

            with self.assertRaises(ValueError):

                Settings.from_env()

    def test_ollama_embed_request(self):

        with patch.dict(
            os.environ, {}, clear=True
        ), patch("ai.provider._post") as post:

            post.return_value = {
                "embeddings": [[1.0, 2.0]]
            }

            provider = OllamaEmbedding(
                Settings.from_env()
            )

            result = provider.embed(["test"])

            self.assertEqual(
                result,
                [[1.0, 2.0]]
            )

            self.assertTrue(
                post.call_args.args[0].endswith(
                    "/api/embed"
                )
            )

    def test_ollama_chat_request(self):

        raw = {
            "insufficient_evidence": True,
            "claims": []
        }

        with patch.dict(
            os.environ, {}, clear=True
        ), patch("ai.provider._post") as post:

            post.return_value = {
                "message": {
                    "content": json.dumps(raw)
                }
            }

            provider = OllamaChat(
                Settings.from_env()
            )

            result = provider.generate(
                "system",
                "payload"
            )

            self.assertEqual(result, raw)

            self.assertTrue(
                post.call_args.args[0].endswith(
                    "/api/chat"
                )
            )

    def test_invalid_timeout(self):

        env = {
            "OBSERVER_AI_TIMEOUT": "3601"
        }

        with patch.dict(os.environ, env, clear=True):

            with self.assertRaises(ValueError):

                Settings.from_env()


if __name__ == "__main__":
    unittest.main()
