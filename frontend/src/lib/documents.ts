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
