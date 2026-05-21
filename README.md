# Dokubase

Self-hostable semantic knowledge base search API. Upload documents, automatically chunk and embed them, then search with vector similarity, BM25 full-text, or hybrid (RRF fusion) — all through a single REST endpoint.

Built for support teams, internal wikis, and any use case where you need semantic search over a growing document corpus without sending data to third-party APIs.

## Architecture

```
                  ┌──────────────────────────────────────────────────────────────┐
                  │                         Dokubase                            │
                  │                                                              │
  Upload ────────►│  FastAPI ──── Celery Worker                                 │
  (PDF/MD/TXT)    │    │              │                                          │
                  │    │         chunk + embed                                   │
  Search ────────►│    │         (sentence-transformers                          │
  (POST /search)  │    │          all-MiniLM-L6-v2)                             │
                  │    │              │                                          │
                  │    ▼              ▼                                          │
                  │  ┌─────┐    ┌──────────┐    ┌───────┐                       │
                  │  │Redis │    │PostgreSQL│    │Webhooks│                      │
                  │  │      │    │+ pgvector│    │(HMAC)  │                      │
                  │  └─────┘    └──────────┘    └───────┘                       │
                  └──────────────────────────────────────────────────────────────┘
```

**Four containers, zero external API calls.** Embeddings run locally via `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions), downloaded at Docker build time.

| Component | Role |
|---|---|
| **FastAPI API** | REST endpoints, auth, rate limiting, search query embedding |
| **Celery Worker** | Async document processing (chunking, embedding, webhook delivery) |
| **PostgreSQL 16 + pgvector** | Documents, chunks, vector storage (IVFFlat index), full-text search (GIN + tsvector) |
| **Redis 7** | Celery broker/backend, rate limiting (sliding window sorted sets), caching |

## Features

- **Three search modes** — pure vector (cosine similarity), keyword (BM25 via tsvector), or hybrid (Reciprocal Rank Fusion)
- **Multi-tenant namespaces** — each namespace has isolated documents, API keys, and webhooks
- **Async document processing** — upload returns `202 Accepted`, Celery handles the rest
- **Format support** — PDF (PyMuPDF text extraction), Markdown (heading-aware chunking), plain text
- **Webhook notifications** — HMAC-signed `document.completed` / `document.failed` events with exponential retry
- **Rate limiting** — per-key sliding window via Redis sorted sets
- **API key management** — SHA-256 hashed keys with `dk_ns_` prefix, revokable by prefix
- **Deduplication** — SHA-256 content checksums prevent duplicate uploads per namespace
- **Structured logging** — JSON logs via structlog in production, console renderer in dev
- **Health checks** — `/health` probes database and Redis connectivity

## Tech Stack

| Layer | Technology |
|---|---|
| API framework | FastAPI, Uvicorn, Pydantic v2 |
| Database | PostgreSQL 16, asyncpg (async), psycopg (sync worker) |
| Vector search | pgvector (IVFFlat, cosine distance) |
| Full-text search | PostgreSQL tsvector + GIN index, `ts_rank` |
| Embeddings | sentence-transformers `all-MiniLM-L6-v2` (384-dim, local) |
| Task queue | Celery 5 with Redis broker |
| ORM / migrations | SQLAlchemy 2.0 (async), Alembic |
| PDF extraction | PyMuPDF (fitz) |
| Auth | API key hashing (SHA-256), admin key for namespace management |
| Rate limiting | Redis sorted sets (sliding window, per-key RPM) |
| Serialization | orjson (default response class) |
| Logging | structlog (JSON in production, console in dev) |
| Testing | pytest, pytest-asyncio, factory-boy |

## Quickstart

### Prerequisites

- Docker and Docker Compose
- Ports `5433`, `6380`, `8000` available

### 1. Configure environment

```bash
cp .env.example .env
```

The defaults work out of the box for local development.

### 2. Start services

```bash
docker compose --env-file .env up --build -d
```

First build takes a few minutes — downloads the embedding model (~90MB) and bakes it into the image.

### 3. Run migrations

```bash
docker compose exec api alembic upgrade head
```

Creates 6 tables: `namespaces`, `api_keys`, `documents`, `document_chunks`, `webhook_endpoints`, `webhook_deliveries`.

### 4. Verify

```bash
curl http://localhost:8000/health
```

Interactive API docs: **http://localhost:8000/docs**

## API Usage

### Create a namespace (admin)

```bash
curl -X POST http://localhost:8000/namespaces \
  -H "X-API-Key: dk_admin_change_me_in_production" \
  -H "Content-Type: application/json" \
  -d '{"slug": "docs", "display_name": "Documentation"}'
```

Returns a namespace-scoped API key (starts with `dk_ns_`). Save it — shown only once.

### Generate additional API keys (admin)

```bash
curl -X POST http://localhost:8000/namespaces/docs/keys \
  -H "X-API-Key: dk_admin_change_me_in_production" \
  -H "Content-Type: application/json" \
  -d '{"label": "dev-key"}'
```

### Upload a document

```bash
curl -X POST http://localhost:8000/documents \
  -H "X-API-Key: dk_ns_YOUR_KEY" \
  -F "file=@document.pdf"
```

Returns `202 Accepted`. The Celery worker processes the document asynchronously:
1. Extract text (PyMuPDF for PDF, UTF-8 decode for text/markdown)
2. Chunk with overlap (512 chars, 64 overlap — configurable)
3. Batch embed via `all-MiniLM-L6-v2`
4. Store chunks + embeddings in PostgreSQL/pgvector
5. Fire `document.completed` webhook (if configured)

### Search

```bash
curl -X POST http://localhost:8000/search \
  -H "X-API-Key: dk_ns_YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"query": "how to reset password", "mode": "hybrid", "top_k": 10}'
```

**Search modes:**

| Mode | How it works |
|---|---|
| `vector` | Cosine similarity on pgvector embeddings |
| `keyword` | BM25 full-text search via PostgreSQL tsvector + `ts_rank` |
| `hybrid` | Reciprocal Rank Fusion — fetches 2x from both, merges by `1/(k + rank)` |

### Webhooks

```bash
# Register endpoint
curl -X POST http://localhost:8000/webhooks \
  -H "X-API-Key: dk_ns_YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://your-server.com/webhook", "events": ["document.completed", "document.failed"]}'

# List delivery logs
curl http://localhost:8000/webhooks/1/deliveries \
  -H "X-API-Key: dk_ns_YOUR_KEY"
```

Deliveries are HMAC-signed (`X-Dokubase-Signature` header) and retried with exponential backoff (up to 5 attempts).

## API Endpoints

### Namespaces (admin key required)

| Method | Path | Description |
|---|---|---|
| `POST` | `/namespaces` | Create namespace (returns API key) |
| `GET` | `/namespaces` | List all namespaces |
| `GET` | `/namespaces/{slug}` | Get namespace details |
| `DELETE` | `/namespaces/{slug}` | Delete namespace and all data |
| `POST` | `/namespaces/{slug}/keys` | Issue new API key |
| `GET` | `/namespaces/{slug}/keys` | List API keys (prefix only) |
| `DELETE` | `/namespaces/{slug}/keys/{prefix}` | Revoke API key |

### Documents (namespace key required)

| Method | Path | Description |
|---|---|---|
| `POST` | `/documents` | Upload document (202 async) |
| `GET` | `/documents` | List documents (paginated) |
| `GET` | `/documents/{id}` | Get document details |
| `GET` | `/documents/{id}/chunks` | Get document chunks |
| `DELETE` | `/documents/{id}` | Delete document and chunks |

### Search (namespace key required)

| Method | Path | Description |
|---|---|---|
| `POST` | `/search` | Semantic / keyword / hybrid search |

### Webhooks (namespace key required)

| Method | Path | Description |
|---|---|---|
| `POST` | `/webhooks` | Register webhook endpoint |
| `GET` | `/webhooks` | List webhook endpoints |
| `PATCH` | `/webhooks/{id}` | Update webhook endpoint |
| `DELETE` | `/webhooks/{id}` | Delete webhook endpoint |
| `GET` | `/webhooks/{id}/deliveries` | List delivery logs |

### Health

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness/readiness probe |

## Project Structure

```
dokubase/
├── api/                    # FastAPI application
│   ├── app.py              # App factory, lifespan, exception handlers
│   ├── deps.py             # DI: sessions, auth, rate limiting
│   ├── middleware/
│   │   └── logging.py      # Request/response structured logging
│   └── routes/
│       ├── health.py       # GET /health
│       ├── namespaces.py   # Namespace + API key CRUD
│       ├── documents.py    # Document upload, list, delete
│       ├── search.py       # POST /search (vector/keyword/hybrid)
│       └── webhooks.py     # Webhook endpoint management
├── core/                   # Cross-cutting concerns
│   ├── config.py           # Pydantic settings (DOKUBASE_ env prefix)
│   ├── db.py               # Async + sync engine factories
│   ├── redis.py            # Redis pool lifecycle
│   ├── logging.py          # structlog configuration
│   ├── exceptions.py       # Domain exception hierarchy
│   └── security.py         # API key generation, hashing, verification
├── models/                 # SQLAlchemy ORM models
│   ├── base.py             # Declarative base + TimestampMixin
│   ├── namespace.py        # Namespace, ApiKey
│   ├── document.py         # Document, DocumentChunk (pgvector + tsvector)
│   └── webhook.py          # WebhookEndpoint, WebhookDelivery
├── schemas/                # Pydantic request/response schemas
│   ├── common.py           # OrmBase, PaginatedResponse[T], ErrorResponse
│   ├── namespace.py        # Namespace + API key schemas
│   ├── document.py         # Document + chunk schemas
│   ├── search.py           # SearchRequest, SearchHit, SearchResponse
│   └── webhook.py          # Webhook endpoint + delivery schemas
├── repositories/           # Data access layer (raw SQL for search)
│   ├── base.py             # Generic async CRUD base
│   ├── namespace.py        # Namespace + API key queries
│   ├── document.py         # Document + chunk queries
│   ├── search.py           # Vector, keyword, hybrid search (raw SQL)
│   └── webhook.py          # Webhook + delivery queries
├── services/               # Business logic layer
│   ├── namespace.py        # Namespace lifecycle, key management
│   ├── document.py         # Upload, processing dispatch, deduplication
│   ├── search.py           # Search orchestration (embed query + retrieve)
│   ├── webhook.py          # Webhook endpoint management
│   ├── embedding.py        # EmbeddingProvider protocol + SentenceTransformer impl
│   └── chunking/
│       ├── base.py         # ChunkingStrategy protocol + MIME registry
│       ├── plain.py        # Plain text chunker (character-based split)
│       ├── markdown.py     # Markdown chunker (heading-aware boundaries)
│       └── pdf.py          # PDF chunker (PyMuPDF extraction + plain split)
├── worker/                 # Celery background tasks
│   ├── celery_app.py       # Celery configuration (queues: documents, webhooks)
│   ├── signals.py          # Worker startup: pre-load embedding model
│   └── tasks/
│       ├── process_document.py  # Chunk → embed → persist pipeline
│       └── deliver_webhook.py   # HMAC-signed delivery with retry
└── cli.py                  # Click CLI: run_api, run_worker
```

## Database Schema

```
namespaces ──────┐
  id              │
  public_id       │
  slug (unique)   │
  display_name    ├──< api_keys
                  │      namespace_id (FK)
                  │      key_hash (indexed)
                  │      key_prefix
                  │      rate_limit_rpm
                  │
                  ├──< documents
                  │      namespace_id (FK)
                  │      public_id
                  │      filename, mime_type
                  │      status (pending/completed/failed)
                  │      checksum_sha256 (unique per namespace)
                  │      │
                  │      └──< document_chunks
                  │             document_id (FK)
                  │             namespace_id (FK)
                  │             content
                  │             embedding (vector(384), IVFFlat index)
                  │             content_tsv (tsvector, GIN index)
                  │
                  └──< webhook_endpoints
                         namespace_id (FK)
                         url, secret (HMAC)
                         events[] (ARRAY)
                         │
                         └──< webhook_deliveries
                                status, attempts
                                payload (JSONB)
```

## Configuration

All settings via environment variables with `DOKUBASE_` prefix:

| Variable | Default | Description |
|---|---|---|
| `DOKUBASE_DB_HOST` | — | PostgreSQL host |
| `DOKUBASE_DB_PORT` | `5432` | PostgreSQL port |
| `DOKUBASE_DB_NAME` | `dokubase` | Database name |
| `DOKUBASE_DB_USER` | — | Database user |
| `DOKUBASE_DB_PASSWORD` | — | Database password |
| `DOKUBASE_REDIS_URL` | `redis://redis:6379/0` | Redis connection URL |
| `DOKUBASE_CELERY_BROKER_URL` | `redis://redis:6379/1` | Celery broker |
| `DOKUBASE_CELERY_RESULT_BACKEND` | `redis://redis:6379/2` | Celery results |
| `DOKUBASE_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Embedding model |
| `DOKUBASE_EMBEDDING_DIMENSION` | `384` | Vector dimensions |
| `DOKUBASE_CHUNK_SIZE` | `512` | Characters per chunk |
| `DOKUBASE_CHUNK_OVERLAP` | `64` | Overlap between chunks |
| `DOKUBASE_SEARCH_TOP_K` | `10` | Default search results |
| `DOKUBASE_SEARCH_RRF_K` | `60` | RRF fusion constant |
| `DOKUBASE_RATE_LIMIT_RPM` | `60` | Default requests/minute per key |
| `DOKUBASE_ADMIN_API_KEY` | — | Admin key for namespace management |
| `DOKUBASE_CORS_ORIGINS` | `*` | Allowed CORS origins |
| `DOKUBASE_MAX_UPLOAD_MB` | `50` | Max upload size |

## Development

```bash
# Run unit tests (no Docker needed)
make test-unit

# Run all tests (requires Docker)
make test

# Lint
make lint

# Format
make fmt

# Tail logs
make logs

# Open psql
make psql

# Shell into API container
make shell
```

## Docker Services

| Service | Image | Port | Health Check |
|---|---|---|---|
| `db` | `pgvector/pgvector:pg16` | `5433:5432` | `pg_isready` |
| `redis` | `redis:7-alpine` | `6380:6379` | `redis-cli ping` |
| `api` | Custom (Python 3.12-slim) | `8000:8000` | `curl /health` |
| `worker` | Custom (Python 3.12-slim) | — | — |

## License

MIT
