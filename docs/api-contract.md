# Dachuko API Contract — v1

Base URL: `http://localhost:8000`

All request and response bodies use JSON unless otherwise specified.

## 1. Common conventions

### Authentication

Protected endpoints require:

```http
Authorization: Bearer <access_token>
```

The backend identifies the user from the token. Clients must not send `user_id` to decide ownership.

### Identifiers and timestamps

- All resource IDs are UUIDs.
- Timestamps use ISO 8601 format in UTC.
- JSON field names use `snake_case`.

### Standard error response

Every API error uses this format:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable explanation."
  }
}
```

## 2. Authentication

### POST /api/auth/register

Create a new user account.

Request:

```json
{
  "email": "user@example.com",
  "password": "securepassword"
}
```

Response: `201 Created`

```json
{
  "user": {
    "id": "uuid",
    "email": "user@example.com",
    "created_at": "2026-12-07T10:00:00Z"
  },
  "access_token": "token",
  "token_type": "bearer"
}
```

Errors:
- `409 EMAIL_ALREADY_EXISTS`
- `422 VALIDATION_ERROR`

### POST /api/auth/login

Request:

```json
{
  "email": "user@example.com",
  "password": "securepassword"
}
```

Response: `200 OK`

```json
{
  "user": {
    "id": "uuid",
    "email": "user@example.com"
  },
  "access_token": "token",
  "token_type": "bearer"
}
```

Errors:
- `401 INVALID_CREDENTIALS`
- `422 VALIDATION_ERROR`

### GET /api/auth/me

Get the currently authenticated user.

Response: `200 OK`

```json
{
  "id": "uuid",
  "email": "user@example.com",
  "created_at": "2026-12-07T10:00:00Z"
}
```

Errors:
- `401 UNAUTHORIZED`

## 3. Documents

Document processing states:

- `pending`: Accepted, waiting for processing.
- `processing`: Extraction, chunking or embedding is in progress.
- `completed`: Article successfully indexed.
- `failed`: Processing failed.

### POST /api/documents

Save an article using its URL.

Request:

```json
{
  "url": "https://example.com/linux-memory-management"
}
```

Response: `202 Accepted`

```json
{
  "id": "uuid",
  "url": "https://example.com/linux-memory-management",
  "title": null,
  "status": "pending",
  "created_at": "2026-12-07T10:30:00Z"
}
```

The backend fetches, extracts, chunks, embeds and stores the article asynchronously.

Errors:
- `422 INVALID_URL`
- `409 DUPLICATE_DOCUMENT`
- `401 UNAUTHORIZED`

### GET /api/documents

List the authenticated user's documents.

Query parameters:
- `limit`: Number of results, default 20, maximum 100.
- `offset`: Number of results to skip, default 0.
- `status`: Optional processing-state filter.

Example:

`GET /api/documents?limit=20&offset=0&status=completed`

Response: `200 OK`

```json
{
  "items": [
    {
      "id": "uuid",
      "url": "https://example.com/article",
      "title": "Example Article",
      "status": "completed",
      "created_at": "2026-12-07T10:30:00Z"
    }
  ],
  "pagination": {
    "limit": 20,
    "offset": 0,
    "total": 1
  }
}
```

### GET /api/documents/{id}

Get an individual document, including its extracted article content.

Response: `200 OK`

```json
{
  "id": "uuid",
  "url": "https://example.com/article",
  "title": "Example Article",
  "content": "Extracted article text...",
  "status": "completed",
  "created_at": "2026-12-07T10:30:00Z"
}
```

Errors:
- `404 DOCUMENT_NOT_FOUND`

### DELETE /api/documents/{id}

Delete a document and its associated chunks.

Response: `204 No Content`

Errors:
- `404 DOCUMENT_NOT_FOUND`

## 4. Search

### POST /api/search

Search saved articles using keyword and semantic retrieval.

Request:

```json
{
  "query": "How does Linux avoid copying memory during fork?",
  "limit": 5
}
```

Response: `200 OK`

```json
{
  "query": "How does Linux avoid copying memory during fork?",
  "results": [
    {
      "document_id": "uuid",
      "title": "Understanding Linux Copy-on-Write",
      "url": "https://example.com/linux-cow",
      "rank": 1,
      "score": 0.032,
      "retriever_matched": [
        "keyword",
        "vector"
      ],
      "matched_chunks": [
        {
          "chunk_id": "uuid",
          "passage": "Linux initially allows parent and child processes to share physical memory pages...",
          "highlight": "share physical memory pages"
        }
      ]
    }
  ]
}
```

Definitions:
- `rank`: Final result position, starting at 1.
- `score`: Raw Reciprocal Rank Fusion score. It is not a probability or percentage.
- `retriever_matched`: Which retrieval methods found the document (`keyword`, `vector`).
- `matched_chunks`: Relevant passages from that document.

Errors:
- `422 INVALID_QUERY`
- `401 UNAUTHORIZED`

## 5. Collections

### POST /api/collections

Create a collection.

Request:

```json
{
  "name": "Operating Systems"
}
```

Response: `201 Created`

```json
{
  "id": "uuid",
  "name": "Operating Systems",
  "created_at": "2026-12-07T10:30:00Z"
}
```

### GET /api/collections

List the authenticated user's collections.

Response: `200 OK`

```json
{
  "items": [
    {
      "id": "uuid",
      "name": "Operating Systems",
      "document_count": 3
    }
  ]
}
```

### GET /api/collections/{id}

Get a collection and its documents.

Response: `200 OK`

```json
{
  "id": "uuid",
  "name": "Operating Systems",
  "documents": [
    {
      "id": "uuid",
      "title": "Understanding Linux Copy-on-Write",
      "url": "https://example.com/linux-cow",
      "status": "completed"
    }
  ]
}
```

### PATCH /api/collections/{id}

Rename a collection.

Request:

```json
{
  "name": "Linux Internals"
}
```

Response: `200 OK`

```json
{
  "id": "uuid",
  "name": "Linux Internals"
}
```

### DELETE /api/collections/{id}

Delete a collection. Documents themselves are not deleted.

Response: `204 No Content`

### POST /api/collections/{id}/documents

Add a document to a collection.

Request:

```json
{
  "document_id": "uuid"
}
```

Response: `201 Created`

```json
{
  "collection_id": "uuid",
  "document_id": "uuid"
}
```

### DELETE /api/collections/{id}/documents/{document_id}

Remove a document from a collection without deleting the document itself.

Response: `204 No Content`

## 6. Common error codes

| HTTP status | Error code | Meaning |
|---|---|---|
| 400 | BAD_REQUEST | Malformed request |
| 401 | UNAUTHORIZED | Missing or invalid authentication |
| 401 | INVALID_CREDENTIALS | Incorrect login details |
| 403 | FORBIDDEN | User is not allowed to perform this operation |
| 404 | DOCUMENT_NOT_FOUND | Requested document does not exist or is not accessible |
| 404 | COLLECTION_NOT_FOUND | Requested collection does not exist or is not accessible |
| 409 | EMAIL_ALREADY_EXISTS | Email is already registered |
| 409 | DUPLICATE_DOCUMENT | User has already saved this URL |
| 422 | VALIDATION_ERROR | Request fields failed validation |
| 422 | INVALID_URL | URL is invalid or unsupported |
| 422 | INVALID_QUERY | Search query is empty or invalid |
| 500 | INTERNAL_ERROR | Unexpected server error |

All errors use the common error envelope defined above.

## 7. Ownership and security rules

1. Users can access only their own documents and collections.
2. Users cannot add another user's document to their collection.
3. Users cannot read, modify or delete another user's resources.
4. Passwords must be hashed before storage and must never appear in API responses.
5. The backend must validate URLs before fetching them to prevent SSRF.
6. The backend must enforce request-size and pagination limits.

## 8. Processing behaviour

When a document is submitted:

1. The backend validates and accepts the URL.
2. A document record is created with `pending` status.
3. Background processing extracts and cleans the article.
4. The article is chunked and embeddings are generated.
5. Chunks and embeddings are stored.
6. The document status becomes `completed`.

If processing fails, status becomes `failed`, with an appropriate error code and message available through the document detail response.

The frontend should use `GET /api/documents/{id}` to check processing status.

---

**Contract version:** 1.0  
**Status:** Proposed — frontend and backend developers must agree before implementation.