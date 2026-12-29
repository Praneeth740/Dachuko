import { apiRequest } from './api'

export interface Document {
  id: string
  original_url: string
  title: string | null
  status: string
  error_code: string | null
  error_message: string | null
  attempts: number
  created_at: string
  updated_at: string
  source_platform: string
  content_type: string
  source_metadata: Record<string, unknown>
}

export function getDocuments() {
  return apiRequest<Document[]>('/api/documents')
}

export function saveDocument(url: string) {
  return apiRequest<Document>('/api/documents', {
    method: 'POST',
    body: JSON.stringify({ url }),
  })
}

export interface DocumentContent {
  id: string
  title: string | null
  original_url: string
  status: string
  content: string | null
}

export function getDocumentContent(documentId: string) {
  return apiRequest<DocumentContent>(
    `/api/documents/${documentId}/content`,
  )
}

export function reprocessDocument(documentId: string) {
  return apiRequest<Document>(`/api/documents/${documentId}/reprocess`, {
    method: 'POST',
  })
}

export function deleteDocument(documentId: string) {
  return apiRequest<void>(`/api/documents/${documentId}`, {
    method: 'DELETE',
  })
}
