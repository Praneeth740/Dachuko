import { apiRequest } from './api'

export interface DocumentSearchResult {
  document_id: string
  title: string | null
  url: string
  source_platform: string
  content_type: string
  rrf_score: number
  matched_passages_count: number
  best_match_snippet: string
  best_match_start_seconds: number | null
  timestamp_url: string | null
}

export interface DocumentMatchResult {
  document_id: string
  title: string | null
  url: string
  chunk_index: number
  snippet: string
  rrf_score: number
  start_seconds: number | null
  end_seconds: number | null
  timestamp_url: string | null
}

export function searchDocuments(
  query: string,
  limit: number = 4,
) {
  const params = new URLSearchParams({
    q: query,
    limit: String(limit),
  })

  return apiRequest<DocumentSearchResult[]>(
    `/api/search/hybrid?${params.toString()}`,
  )
}

export function getDocumentMatches(
  documentId: string,
  query: string,
  limit: number = 10,
) {
  const params = new URLSearchParams({
    q: query,
    limit: String(limit),
  })

  return apiRequest<DocumentMatchResult[]>(
    `/api/search/documents/${documentId}/matches?${params.toString()}`,
  )
}
