
import { apiRequest } from './api'

export interface SearchResult {
  document_id: string
  title: string | null
  url: string
  chunk_index: number
  snippet: string
  rrf_score: number
}

export function searchDocuments(
  query: string,
  limit: number = 10,
) {
  const params = new URLSearchParams({
    q: query,
    limit: String(limit),
  })

  return apiRequest<SearchResult[]>(
    `/api/search/hybrid?${params.toString()}`,
  )
}
