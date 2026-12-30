"""Build a local Observer AI semantic index."""

import argparse

from ai.embeddings import EmbeddingCache
from ai.provider import embedding_provider

from ai.retrieval import (
    evidence_from_frame,
    SemanticRetriever
)

from ai.settings import Settings


def main():

    parser = argparse.ArgumentParser(
        description="Build the Observer semantic index."
    )

    parser.add_argument(
        "--kind",
        choices=["incident", "article"]
    )

    args = parser.parse_args()

    settings = Settings.from_env()

    import db

    frame = db.load_all()

    if args.kind:

        frame = frame[
            frame["kind"] == args.kind
        ]

    evidence = evidence_from_frame(frame)

    cache = EmbeddingCache(
        settings.index_path,
        embedding_provider(settings),
        settings.batch_size
    )

    print(
        f"Indexing {len(evidence)} source records "
        f"using Ollama/{settings.embed_model}."
    )

    retriever = SemanticRetriever(
        evidence,
        cache
    )

    matrix = retriever.index()

    print(
        f"Indexed {matrix.shape[0]} records; "
        f"{matrix.shape[1]} dimensions."
    )


if __name__ == "__main__":
    main()