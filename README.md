# LinkCoin
# LinkCoin — Agentic Document Reader

> A "smart reading pad": RAG over uploaded PDFs, fused with an agent that decides when to pull live web context and maps it back to the exact section of the document you're reading.

---

## 1. Problem & Scope

Static RAG answers questions from a document's own embeddings only. This project adds an **agent layer** on top that decides, per query, whether to:

- answer from the document alone,
- pull in current/external information from the web, or
- do both and synthesize a combined, cited answer.

The differentiator is **context-mapping**: web search queries are conditioned on the local chunk the user is reading, not just the raw question — so results stay anchored to *where* in the document they're relevant.

**MVP scope:** single PDF, single user session, one FastAPI backend, one vector store. No multi-doc, no multi-user auth, no real-time collab in v1.

---

## 2. High-Level Architecture

```
                        ┌────────────────────┐
                        │      Frontend        │
                        │  (upload PDF, chat)   │
                        └──────────┬───────────┘
                                   │ REST / WS
                        ┌──────────▼───────────┐
                        │      FastAPI          │
                        │  /upload  /chat  /doc │
                        └──────────┬───────────┘
                                   │
                 ┌─────────────────┼─────────────────┐
                 │                                     │
        ┌────────▼────────┐               ┌───────────▼────────────┐
        │  Ingestion       │               │  Agent Orchestrator     │
        │  Pipeline        │               │  (LangGraph ReAct loop) │
        │  - parse PDF     │               └───────────┬────────────┘
        │  - chunk         │                            │
        │  - embed         │            ┌───────────────┼────────────────┐
        └────────┬─────────┘            │               │                │
                 │                ┌──────▼─────┐  ┌──────▼──────┐  ┌──────▼──────┐
        ┌────────▼─────────┐      │ doc_search  │  │ web_search  │  │  synthesizer │
        │  Vector Store     │◄─────┤   tool      │  │    tool     │  │    (LLM)     │
        │  (FAISS/pgvector) │      └─────────────┘  └─────────────┘  └──────────────┘
        └────────┬─────────┘
                 │
        ┌────────▼─────────┐
        │  Redis            │
        │  - session state  │
        │  - response cache │
        └───────────────────┘
```

---

## 3. Data Architecture

### 3.1 Ingestion pipeline
1. **Parse** — extract text + page numbers from PDF (`pypdf` / `pdfplumber`; use OCR fallback for scanned docs).
2. **Chunk** — split by semantic/paragraph boundaries, not fixed char count. Target ~400–600 tokens/chunk with ~15% overlap. Preserve page number + section heading in metadata (needed for citation and context-mapping later).
3. **Embed** — embedding model of choice (OpenAI/Voyage/local via Ollama, matching your Atena setup). Store vectors + metadata.
4. **Index** — write to vector store with metadata filters enabled (doc_id, page, section, chunk_id).

### 3.2 Vector store schema

| Field | Type | Notes |
|---|---|---|
| `chunk_id` | UUID | primary key |
| `doc_id` | UUID | groups chunks by source document |
| `page_number` | int | for citation + context-mapping |
| `section_title` | string, nullable | from heading detection |
| `text` | text | raw chunk content |
| `embedding` | vector(N) | dims depend on embedding model |
| `token_count` | int | for context-budget management |
| `created_at` | timestamp | |

Use **FAISS** for local/dev (matches your Atena stack) or **pgvector** if you want persistence + metadata filtering without a separate service — pgvector is the better call once you move past single-session MVP, since Postgres gives you doc/session/user relations for free.

### 3.3 Session / cache store (Redis)

| Key pattern | Value | TTL |
|---|---|---|
| `session:{session_id}:doc` | active doc_id, current page/chunk user is viewing | session lifetime |
| `session:{session_id}:history` | chat turn history (list) | session lifetime |
| `websearch:{query_hash}` | cached web search result | 15–60 min |
| `docsearch:{doc_id}:{query_hash}` | cached retrieval result | 1 hr |

Redis pub/sub isn't needed here (that was the LinkCoin crypto-streaming project) — this is plain cache + session state, so simple key-value with TTLs is enough.

### 3.4 Metadata / relational store (Postgres, once you outgrow SQLite)

```
documents(doc_id, filename, uploaded_at, page_count, status)
sessions(session_id, doc_id, created_at)
chat_turns(turn_id, session_id, role, content, cited_chunks[], created_at)
```

---

## 4. Agent Architecture

Use **LangGraph** (not plain LCEL) — you need branching + loops, which LangGraph's state graph handles natively.

**Nodes:**
- `router` — decides doc_search / web_search / both, based on query + confidence of local retrieval
- `doc_search` — FAISS/pgvector similarity search, returns top-k chunks with page metadata
- `web_search` — web search tool, query *conditioned* on the current chunk's section context (this is the context-mapping step)
- `sufficiency_check` — did retrieved context answer the question? if not, loop back with a refined query (Reflexion-style: store a short note on what was missing, retry once, then give up gracefully)
- `synthesizer` — final LLM call, cites both doc chunks (page #) and web sources (URL)

**Routing signal:** if doc_search similarity scores are all below a threshold, or the query contains temporal/current-event language ("latest", "current", "as of 2026"), trigger web_search.

---

## 5. API Design (FastAPI)

```
POST   /documents/upload          → upload + trigger ingestion pipeline
GET    /documents/{doc_id}/status → ingestion status (parsing/chunking/embedding/ready)
POST   /sessions                  → create session bound to a doc_id
POST   /sessions/{id}/chat        → send a query, returns agent response + citations
GET    /sessions/{id}/history     → chat history
```

Streaming: use WebSocket or SSE on `/chat` so the frontend can show the agent's tool calls live (nice UX touch — "searching document...", "searching web...").

---

## 6. Suggested Folder Structure

```
linkcoin/
├── app/
│   ├── main.py
│   ├── api/            # route handlers
│   ├── ingestion/       # parse, chunk, embed
│   ├── agent/            # LangGraph graph, nodes, tools
│   ├── stores/            # vector store + redis + postgres clients
│   └── schemas/            # pydantic models
├── tests/
├── docker-compose.yml     # fastapi + redis + postgres/pgvector
└── requirements.txt
```

---

## 7. Build Roadmap

**Phase 1 — MVP (single doc, single session)**
- PDF upload → chunk → embed → FAISS
- Basic doc-only RAG chat endpoint (no agent yet)

**Phase 2 — Add the agent**
- LangGraph router + web_search tool
- Context-conditioned web queries
- Citation formatting (page # + URL)

**Phase 3 — Persistence & multi-doc**
- Move FAISS → pgvector
- Multi-document sessions
- Redis caching for repeated queries

**Phase 4 — Polish**
- Streaming responses (SSE/WS)
- Sufficiency-check / retry loop (Reflexion pattern)
- Deploy: Docker → AWS (ECS/EC2), matching your existing deployment pattern

---

## 8. Environment Variables

```
EMBEDDING_MODEL=
LLM_MODEL=
VECTOR_STORE=faiss|pgvector
POSTGRES_URL=
REDIS_URL=
WEB_SEARCH_API_KEY=
```

---

## 9. Open Questions to Resolve Before Building

- Which embedding model — local (Ollama, free, matches Atena) vs hosted (better quality, costs money)?
- Web search API — which provider (Tavily, Brave Search API, SerpAPI)?
- Auth — skip for MVP, add JWT later if this becomes multi-user?