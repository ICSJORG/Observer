"""Standalone Observer AI tab. No external calls until explicit submission."""
import sqlite3

import streamlit as st

from ai.analytics import filter_scope, summarize_scope
from ai.assistant import ObserverAssistant, InvalidAnswer
from ai.embeddings import EmbeddingCache, EmbeddingError
from ai.provider import chat_provider, embedding_provider, ProviderError
from ai.retrieval import evidence_from_frame, SemanticRetriever
from ai.settings import Settings


def _options(df, name):
    return sorted(str(value) for value in df[name].dropna().unique())


def _source_card(source, number, show_similarity=False):
    with st.container(border=True):
        st.text(f"[{number}] {source.source} | {source.kind} | {source.event_date}")
        st.text(source.title or "Untitled")
        st.text(f"Country: {source.country or 'Unknown'} | Category: {source.category or 'Unknown'}")
        if show_similarity:
            st.caption(f"Cosine similarity: {source.similarity:.3f} (not truth confidence)")
        if source.summary:
            st.text(source.summary)
        st.text(f"Record ID: {source.id}")
        if source.url:
            st.link_button(f"Open original source · {number}", source.url)


def render_assistant(df):
    st.header("Observer AI")
    st.caption("Evidence-based research · semantic retrieval · original source citations")
    st.info("AI answers are research drafts, not independently verified findings. "
            "Article rows represent media coverage, not verified incidents.")
    try:
        settings = Settings.from_env()
    except (ValueError, TypeError):
        st.error("Invalid Observer AI configuration. Check the environment variables in OBSERVER_AI.md.")
        return

    st.success("Local Ollama AI")
    
    col1, col2 = st.columns(2)

    col1.metric(
        "Chat model",
        settings.chat_model
    )

    col2.metric(
        "Embedding model",
        settings.embed_model
    )

    st.caption(
        "Observer AI uses locally configured Ollama models."
    )

    with st.form("observer_ai_research_form"):
        st.caption("Research scope (independent of the dashboard filters)")
        left, right = st.columns(2)
        sources = left.multiselect("Sources", _options(df, "source"), key="ai_sources")
        countries = right.multiselect("Countries", _options(df, "country"), key="ai_countries")
        kinds = st.multiselect("Record kinds", _options(df, "kind"),
                               default=["incident"] if "incident" in _options(df, "kind") else [],
                               key="ai_kinds")
        valid_years = df["year"].dropna()
        year_range = None
        if not valid_years.empty:
            first, last = int(valid_years.min()), int(valid_years.max())
            year_range = st.slider("Years", first, last, (first, last), key="ai_years") if first < last else (first, last)
        mode = st.radio("Research mode", ["Ask AI", "Semantic search", "Data summary"], horizontal=True)
        question = st.text_area("Research question or search query", max_chars=1000,
                                placeholder="Which themes appear in press-freedom reporting?",
                                key="ai_question")
        submitted = st.form_submit_button("Run research")

    if not submitted:
        st.caption("Each submission is independent; questions are not sent automatically.")
        return
    scope = filter_scope(df, sources, kinds, countries, years=year_range)
    st.metric("Source rows in scope", len(scope))
    with st.expander("Deterministic dataset summary", expanded=mode == "Data summary"):
        st.dataframe(summarize_scope(scope), hide_index=True, width="stretch")
        st.caption("Raw source rows, not unique incidents or victims; sources may overlap.")
    if mode == "Data summary" or scope.empty:
        return
    if not question.strip():
        st.warning("Enter a research question or search query.")
        return

    try:
        documents = evidence_from_frame(scope)
        cache = EmbeddingCache(settings.index_path, embedding_provider(settings), settings.batch_size)
        retriever = SemanticRetriever(documents, cache, settings.min_similarity)

        with st.spinner("Retrieving evidence. First-time indexing may take several minutes."):
            if mode == "Semantic search":
                hits = retriever.search(question.strip(), limit=settings.top_k)
                if not hits:
                    st.info("No records reached the configured similarity threshold.")
                for number, item in enumerate(hits, 1):
                    _source_card(item, number, show_similarity=True)
                return
            answer = ObserverAssistant(chat_provider(settings), retriever, settings.top_k).ask(question)

        if answer.insufficient_evidence:
            st.info(answer.message)
            return
        st.subheader("Research draft")
        numbers = {item.id: i for i, item in enumerate(answer.sources, 1)}
        for claim in answer.claims:
            refs = " ".join(f"[{numbers[key]}]" for key in claim.citations)
            st.text(claim.text + " " + refs)
        st.caption("Citation IDs are validated; the substantive support for each claim still needs human review.")
        st.subheader("Supporting source records")
        for number, item in enumerate(answer.sources, 1):
            _source_card(item, number)
    except (ProviderError, EmbeddingError, InvalidAnswer) as exc:
        st.error(str(exc))
    except (sqlite3.Error, OSError):
        st.error("Unable to read or write the local embedding cache. Check its path and permissions.")
    except ValueError:
        st.error("Invalid question or source data.")