<img width="1376" height="768" alt="banner" src="https://github.com/user-attachments/assets/ee6e5506-4de3-4721-af85-179ba7d1ce68" />


# Observer

Ingests press-freedom sources into one normalised database (SQLite or PostgreSQL) and serves a
searchable, filterable Streamlit dashboard: trends, a killed-journalists analysis tab, and a Folium map.

Observer also includes **Observer AI**, an optional local research assistant powered by Ollama.
It adds semantic search, evidence-cited research drafts and deterministic data summaries
without changing the original ingestion pipeline or incident database.

## Features

- Multi-source ingestion with SQLite or PostgreSQL storage.
- Interactive filters, trends, incident analysis and geographical visualisation.
- Cross-source deduplication for overlapping CPJ and UNESCO records.
- Local AI-assisted research with source citations and a persistent embedding index.
- Semantic search and scoped data summaries.

## Getting started

Python 3.11+ is recommended. Run these commands from the Observer repository root,
where `app.py` and `db.py` are located.

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it using Git Bash on Windows:

```bash
source .venv/Scripts/activate
```

On Linux or macOS, use `source .venv/bin/activate` instead.

Install dependencies, populate the database and launch the dashboard:

```bash
python -m pip install -r requirements.txt
python ingest_all.py
python -m streamlit run app.py
```

The AI feature requires additional setup described in [Observer AI](#observer-ai).
The original dashboard does not require an Ollama model.
PostgreSQL: `python -m pip install psycopg2-binary`, then `export DATABASE_URL="postgresql+psycopg2://user:pass@host/db"`.
Existing databases are migrated automatically (new columns are added on first run). Re-running is safe:
rows are upserted, so refreshed dataset exports update existing records.

## Sources
| Source | How | Result |
|---|---|---|
| CPJ site feed | `feeds.txt` (`https://cpj.org/feed/atom/`) | articles; country detected from text (heuristic) |
| RSF, 176 country feeds | `feeds.txt` | articles; **country taken from the feed URL** |
| CPJ killed journalists & media workers | `data/imports/cpj-people-list-*.csv` (recognised by its headers) | incidents: type=Killing, circumstance, suspected source of fire, impunity, role, organisation, work-related status, captive/threatened/tortured flags |
| UNESCO Observatory of Killed Journalists | `data/imports/fej001.csv` (recognised by its headers) | incidents: type=Killing, gender, media type, enquiry status, local/foreign, conflict zone, DG statement link |
| Mapping Media Freedom, Council of Europe | CSV/JSON export in `data/imports/` named `MMF.csv`, `COE.csv` | generic importer; extend `CANDIDATES` in `ingest/csv_import.py` if headers differ |
| ACLED | `python ingest_all.py --acled --since 2020-01-01` (needs `ACLED_USERNAME`/`ACLED_PASSWORD`) | events whose notes mention journalists/media workers (heuristic) |

Feed fetching uses conditional GET (state in `data/feed_state.json`; `--refetch` ignores it) and a 0.5 s
delay between requests. Feeds only expose their latest items, so run `ingest_all.py` on a schedule
(cron/launchd) to build history. To update a dataset, drop the new export into `data/imports/` and re-run.

## Data decisions you should know about
- **CPJ and UNESCO overlap** (matched on normalised name + year). The
  dashboard merges them by default ("Count each killing once"); untick to see every source row. Matching is
  exact, so spelling variants and "Unidentified" victims are not merged.
- **Country labels without an ISO code** keep the source's label and are not mapped: CPJ's
  "Israel and the Occupied Palestinian Territory" and "Yugoslavia", and RSF's OECS, Northern
  Cyprus and Morocco / Western Sahara feeds. To map CPJ's combined label, add it to `ALIASES` in `classify.py`
  (that is an editorial choice, so it is not done for you).
- **UNESCO coordinates** in the CSV are country-level points, so they are not stored as event locations.
  Rows without valid country codes stay unattributed.
- Impunity (CPJ) and enquiry status (UNESCO) use different vocabularies and are shown as published.
- The same RSF article can appear in several country feeds and is stored once per country.
- Type/country for RSS text is keyword-based; spot-check before publishing. Check each source's licence
  and attribute it in publications.

## Layout
`config.py` settings · `feeds.txt` feed list · `db.py` schema, upsert, cross-source match key ·
`classify.py` type + country logic · `ingest/` (`rss.py`, `killed_journalists.py`, `csv_import.py`, `acled.py`) ·
`ingest_all.py` CLI · `app.py` dashboard.

## Observer AI

Observer AI is an optional, read-only research module built around retrieval-augmented
generation (RAG). It retrieves relevant records from Observer's own database before
generating an answer. It is designed to assist research, not to replace source
verification or editorial judgement.

### AI features

| Mode | Description | Model required |
|---|---|---|
| **Ask AI** | Retrieves relevant records and generates a structured research draft with numbered source citations. | Embedding and chat models |
| **Semantic search** | Ranks records by their semantic relevance to a natural-language query. | Embedding model only |
| **Data summary** | Computes raw row counts by source and record kind within the selected scope. | None |

Scope controls are independent of the dashboard filters. An empty selection means
all available values for that dimension. Structured incidents are selected by default
when available.

Search and summaries use the original rows returned by `db.load_all()`, rather than the
dashboard's deduplicated DataFrame. Raw row counts must not be interpreted as counts
of unique events or people.

### Install Ollama

Download [Ollama](https://ollama.com/download) and ensure its local service is running.

Download a lightweight chat model and the embedding model:

```bash
ollama pull qwen2.5:3b
ollama pull bge-m3
```

If the Ollama service is not already running, start it in a separate terminal:

```bash
ollama serve
```

Confirm that the models are installed and that the service responds:

```bash
ollama list
curl http://127.0.0.1:11434/api/tags
```

Model files are downloaded separately and are not included in the repository.

### Configure Observer AI

The Ollama-only configuration uses environment variables. The `.env.example` file
documents configuration options but is not automatically loaded by the application.

The following values are a recommended starting configuration for local inference
on machines with limited resources. They are explicit overrides, not a guarantee of
the defaults in every version of the application.

| Environment variable | Suggested value | Purpose |
|---|---|---|
| `OBSERVER_AI_CHAT_MODEL` | `qwen2.5:3b` | Local model for answer generation |
| `OBSERVER_AI_EMBED_MODEL` | `bge-m3` | Local model for document and query embeddings |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local Ollama endpoint |
| `OBSERVER_AI_TIMEOUT` | `600` | Provider request timeout in seconds |
| `OBSERVER_AI_BATCH_SIZE` | `4` | Documents per embedding batch |
| `OBSERVER_AI_TOP_K` | `4` | Maximum retrieved records for a query |
| `OBSERVER_AI_MIN_SIMILARITY` | `0.35` | Minimum cosine similarity; requires corpus-specific calibration |
| `OBSERVER_AI_INDEX` | `data/observer_ai.sqlite3` | Path to the local embedding cache |

For example, in Git Bash:

```bash
export OBSERVER_AI_CHAT_MODEL=qwen2.5:3b
export OBSERVER_AI_EMBED_MODEL=bge-m3
export OLLAMA_BASE_URL=http://127.0.0.1:11434
export OBSERVER_AI_TIMEOUT=600
export OBSERVER_AI_BATCH_SIZE=4
export OBSERVER_AI_TOP_K=4
```

These exports apply to the current shell and its child processes. Set them again
when opening a new terminal, or configure them through your deployment environment.

Ollama is intended to run locally through a loopback address. Use locally downloaded
models rather than cloud-routed models. No external AI API key is required for the
Ollama-only implementation.

### Build the embedding index

From the repository root, optionally build the index before launching the dashboard:

```bash
python -m ai.index --kind incident
```

To index articles instead:

```bash
python -m ai.index --kind article
```

To index both kinds:

```bash
python -m ai.index
```

Pre-indexing is optional: the UI can create embeddings on demand. Initial indexing
may take considerable time depending on the dataset size, hardware and model.
Subsequent searches reuse cached document vectors; new or modified text is embedded
lazily. Query vectors are not cached.

If the original database is empty, populate it with `python ingest_all.py` first.

### Run and use Observer AI

Launch Streamlit from the same Git Bash session in which the configuration was set:

```bash
python -m streamlit run app.py
```

1. Open the **Observer AI** tab.
2. Select a record kind and optionally restrict the source, country or year.
3. Choose **Ask AI**, **Semantic search** or **Data summary**.
4. Submit a query where applicable.
5. Review the returned evidence and inspect original sources before relying on an answer.

Example research questions:

- What information about press freedom is available in the selected records?
- What themes are discussed in the retrieved articles about press freedom?
- What types of press-freedom violations are described by the selected sources?
- What limitations should be considered when interpreting the selected records?

For exact dataset counts, use the Data summary mode and the original dashboard instead
of asking the language model to estimate totals from a handful of retrieved records.

### Change the chat model

For example, to switch to a larger model:

```bash
ollama pull qwen2.5:7b
export OBSERVER_AI_CHAT_MODEL=qwen2.5:7b
python -m streamlit run app.py
```

Stop the previous Streamlit process before restarting it with the new configuration.
A larger model may produce better responses but can require more memory and computation.
Choose a locally installed model that works with the module's structured JSON output.

Changing only the chat model does not require re-indexing documents. Changing the
embedding model requires embeddings for the new model; rebuild or refresh the cache
as appropriate. Never mix vectors from different embedding models.

### Troubleshooting

#### AI provider unavailable or timed out

1. Confirm that Ollama is running and accessible:

   ```bash
   curl http://127.0.0.1:11434/api/tags
   ollama list
   ollama ps
   ```

2. Check that the configured model names match the locally available models.
3. Try a direct request outside Observer:

   ```bash
   ollama run qwen2.5:3b "Reply with a short test message."
   ```

4. Use a lightweight chat model, reduce the embedding batch size and top-k, and
   restrict the research scope.
5. Pre-index the data to avoid embedding a large collection during an interactive query.
6. Restart Streamlit from the terminal where the environment variables were exported.

If necessary, increase the timeout within the bounds enforced by your installed
version of `ai/settings.py`. A larger timeout cannot resolve a stopped service,
missing model, incompatible response or insufficient memory.

#### ModuleNotFoundError: No module named 'db'

Run the index command from the Observer repository root rather than from the
standalone AI package or the `ai/` directory. The original `db.py` must be available
in the repository root.

```bash
python -m ai.index --kind incident
```

#### Rebuild the embedding cache

Stop Streamlit and any indexing workers before removing the configured AI cache.
For the default cache location:

```bash
rm -f data/observer_ai.sqlite3
python -m ai.index --kind incident
```

This recreates incident embeddings. Use the appropriate index options for your data.
Do not delete the original Observer database. If you have configured a different
index path, use that specific path instead.

### AI architecture

```mermaid
flowchart TD
    A[Observer database] --> B[Scoped source records]
    B --> C[Local embedding index]
    Q[Research question] --> D[Ollama query embedding]
    C --> E[Semantic retrieval]
    D --> E
    E --> F[Ranked evidence]
    F --> G[Ollama chat model]
    Q --> G
    G --> H[Structured answer with citations]
    F --> I[Semantic search results]
    B --> J[Deterministic data summary]
```

The generation step receives bounded title and summary excerpts from the retrieved
records. It does not have arbitrary SQL access, external research tools or write
access to the source database.

### AI module layout

```text
ai/
  __init__.py
  settings.py           # Environment-based configuration
  provider.py           # Model provider interface and Ollama requests
  embeddings.py         # Embedding generation and local cache
  retrieval.py          # Semantic ranking and evidence selection
  prompts.py            # Research instructions and output structure
  assistant.py          # Answer generation and citation validation
  analytics.py          # Deterministic scoped summaries
  index.py              # Optional CLI indexing
ui/
  __init__.py
  assistant.py          # Streamlit Observer AI interface
tests/
  test_observer_ai.py   # Offline unit tests
.env.example            # Example environment configuration
.gitignore              # Excludes local runtime artifacts
```

The AI tab is registered in `app.py`. The AI implementation uses NumPy in addition to
the existing requirements. No changes to the original database schema, classification
logic or ingestion connectors are required by the AI module.

### Testing

Run the offline unit tests and check the Python source:

```bash
python -m unittest discover -s tests -v
python -m compileall -q ai ui tests app.py
```

The offline tests use synthetic records and fake embedding/chat providers. They do
not require a running Ollama instance or populated Observer database.

For a real integration test:

1. Start Ollama and Streamlit. Verify that the existing dashboard tabs remain available.
2. Open Observer AI and confirm that model requests occur only when needed.
3. Use Data summary with Ollama stopped and compare scoped counts with the underlying data.
4. Restart Ollama and run a semantic search. Inspect the returned records and URLs.
5. Run Ask AI and manually verify that citations support the generated claims.
6. Ask about information absent from the selected data and check whether the assistant
   appropriately acknowledges insufficient evidence.
7. Stop Ollama and verify that a model request produces a handled provider error.
8. Refresh ingestion and confirm that unchanged vectors are reused while modified
   documents receive new embeddings.

### AI limitations and deployment precautions

- Citation validation checks structure and referenced evidence identifiers, not factual
  entailment. Humans must verify claims and source reliability.
- Semantic similarity is not a probability that a claim is true. Calibrate retrieval
  thresholds and evaluate multilingual performance on the actual corpus.
- Evidence is restricted to bounded title and summary excerpts; this is not full-text
  web crawling or an exhaustive analysis of the entire database.
- Corpus-wide statistics should be computed directly from the selected records rather
  than inferred from top-k search results.
- The embedding cache contains derived vectors and content hashes. Embeddings may
  encode sensitive information; restrict access and rebuild the cache when material
  is removed. Old entries can persist until the cache is deliberately rebuilt.
- Exact coordinates and other detailed incident fields are not separately indexed.
  Titles and summaries may still contain personal information.
- Prompt injection defences reduce, but do not eliminate, unsupported responses.
- Model queries are independent; persistent conversational history and streaming
  responses are not included in the initial implementation.
- No built-in authentication or per-user quotas are included. Keep deployments
  restricted to trusted users until access control and rate limiting are implemented.
- Large indexes are built sequentially. For a multi-user deployment, consider a
  dedicated indexing worker, vector database, authorisation and audit logging.

### Further reading

- [Ollama documentation](https://docs.ollama.com/)
- [Ollama embeddings](https://docs.ollama.com/capabilities/embeddings)
- [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)
- [Ollama model library](https://ollama.com/library)

## Repository hygiene

Keep generated files, caches, virtual environments, credentials and local databases
out of version control. The repository's `.gitignore` should exclude, among other
runtime artifacts:

```gitignore
__pycache__/
*.py[cod]
.pytest_cache/
.venv/
venv/
.env
.env.*
!.env.example
.streamlit/secrets.toml
data/*.db
data/*.db-*
data/*.sqlite
data/*.sqlite-*
data/*.sqlite3
data/*.sqlite3-*
data/feed_state.json
```

Review imported data against the respective sources' licensing and redistribution
terms before committing it.
