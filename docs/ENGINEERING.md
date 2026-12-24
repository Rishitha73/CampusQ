# CampusQ engineering notes

## Source map

| Path | Responsibility |
| --- | --- |
| `run.py` | CLI, demo fixtures, account administration and Waitress |
| `campusq/__init__.py` | Configuration, authentication, per-request DB session, CSRF checks and static routes |
| `campusq/models.py` | Relational schema and SQLite or PostgreSQL connections |
| `campusq/api.py` | Staff and student APIs, version checks, question queue, reporting and feedback |
| `campusq/pdf_worker.py` | PDF extraction in a bounded subprocess with optional Tesseract |
| `campusq/rag.py` | Passage creation, MiniLM inference, ranking, citation checks and Gemini |
| `frontend/` | Login, student and staff application, styles and local assets |
| `model/` | Quantized ONNX encoder and tokenizer |
| `tests/test_campusq.py` | Integration and regression suite |
| `examples/Exam_Fee_Notice.pdf` | Sample document with the answer on the second page |

## The retrieval path

1. A staff account publishes a text notice, FAQ or PDF. The PDF worker preserves page numbers and attempts OCR on scans with very little extractable text. The optional staff summary is labelled separately using page zero.
2. The indexer makes overlapping windows of up to 110 words, normally capped at 820 characters. MiniLM embeds the title and each window, mean pools output tokens using the attention mask and normalizes each vector. A change updates the original source and its chunks in one transaction.
3. The server filters by publication status, expiry, student batch, optional department and optional source. The SQL query applies these conditions before ranking. SQLite computes cosine similarity in NumPy. PostgreSQL uses the pgvector cosine distance operator.
4. Ranking combines 59% semantic similarity, 31% frequency-weighted keyword coverage and 10% exact body-term coverage. Course codes and selected high-impact terms must match. These weights are starting points for a small English corpus. Measure performance on real questions before tuning them.
5. At most four close passages reach the generator. With Gemini enabled, its source IDs must refer to known passages. The application checks numeric tokens against the cited text. This is a heuristic, not a proof of correctness. The server assembles links from the stored metadata.
6. Without an API key, the result is the top matching source passage. If no match qualifies, the student can explicitly forward the question. Normalized duplicate questions in the same department and batch share a queue entry. Staff replies become FAQ documents. Their question followers see an in-app notification on refresh.
7. Opening chat history checks current authorization and document versions. Retracted or replaced answers are hidden in the UI. Original question and answer records may remain in the database until the conversation is deleted. Deleting a conversation does not withdraw an already forwarded question.

## HTTP contract

All endpoints below start with `/api`. The frontend fetches `GET /session` first and sends its `csrf` value as the `X-CSRF-Token` header on each write. Keep the login cookie and use the fresh token returned after login or logout. Body fields are JSON unless a PDF is included, in which case send multipart form data. Error bodies contain an `error` string.

| Method | Route | Role | Body or result |
| --- | --- | --- | --- |
| GET | `/session` | Any | User or null, token, date, departments and generation mode |
| POST | `/login` | Any | `email`, `password` |
| POST | `/logout` | Signed in | Clears the session |
| GET | `/state` | Signed in | Role-filtered documents, user history or staff queue and analytics |
| GET | `/documents/{id}` | Authorized | Metadata, text and indexed passages |
| GET | `/documents/{id}/file` | Authorized | Inline original PDF |
| POST | `/documents` | Staff | `title`, `dept`, `audience`, `answer`, optional `expiry`, optional `file` |
| PUT | `/documents/{id}` | Staff | Publication fields plus current `version`. A replacement file is optional |
| PATCH | `/documents/{id}` | Staff | Boolean `archived` |
| DELETE | `/documents/{id}` | Staff | Removes the current document, PDF and chunks |
| POST | `/documents/{id}/bookmark` | Student | Toggles saved status |
| POST | `/ask` | Student | `q`, optional `chat`, `scope` and `doc`. Returns `answer`, `refs`, `mode` and chat/message IDs |
| DELETE | `/chats/{id}` | Student owner | Deletes the conversation and messages |
| POST | `/messages/{id}/rate` | Student owner | `rating` of `up`, `down` or an empty string |
| POST | `/messages/{id}/forward` | Student owner | Adds the question to the staff queue |
| POST | `/questions/{id}/answer` | Staff | A text FAQ using publication fields |
| POST | `/notifications/read` | Student | Records last read time |
| POST | `/feedback` | Signed in | `body` up to 2,000 characters |

## Testing and operation

The delivered suite covers login boundaries, role enforcement, CSRF, PDF extraction with real file bytes, page-level citations, replacement, bookmarks, expiry, access restrictions, version conflicts, private chat isolation, ratings, duplicate referrals, staff answers, OCR, persistence, source filtering and mocked Gemini failure handling. The local PostgreSQL run used disposable test databases with pgvector. No external Supabase project or live Gemini key was used.

The demo uses generated account passwords on first launch and a secret under the local data directory. Never put that directory, the database or `.env` into version control. For production, use a managed secret and rotate it if exposed. Password resets invalidate existing sessions by increasing the account revision. The request limiter is per server process. Larger deployments need central rate limits, bounded job workers for OCR, pagination and a retrieval benchmark. PostgreSQL currently computes exact vector scores over the authorized corpus.

## Optional Docker setup

The Dockerfile provides an alternative for a team running Docker. Use a separate persistent volume. The following starts a clean app with no sample accounts. The image includes the English Tesseract package.

```sh
docker build -t campusq .
docker volume create campusq-data
docker run --rm -it -v campusq-data:/data campusq python run.py create-user staff office@example.org --name "Academic Office"
docker run --rm -it -v campusq-data:/data campusq python run.py create-user student student@example.org --name "Student One" --batch E3 --branch CSE
docker run --rm -p 127.0.0.1:5000:5000 -v campusq-data:/data campusq
```

Use the same database and secret settings on every container command. If supplying an environment file, set `HOST=0.0.0.0` inside the container while keeping the published host port bound to localhost. The Python path was tested directly. The Dockerfile is supplied for convenience and has not been built in the development environment.

