
import { apiRequest } from './api'
import type { Document } from './documents'

export interface Collection {
  id: string
  name: string
  created_at: string
}

export function getCollections() {
  return apiRequest<Collection[]>('/api/collections')
}

export function createCollection(name: string) {
  return apiRequest<Collection>('/api/collections', {
    method: 'POST',
    body: JSON.stringify({ name }),
  })
}

export function renameCollection(collectionId: string, name: string) {
  return apiRequest<Collection>(`/api/collections/${collectionId}`, {
    method: 'PATCH',
    body: JSON.stringify({ name }),
  })
}

export function deleteCollection(collectionId: string) {
  return apiRequest<{ message: string }>(
    `/api/collections/${collectionId}`,
    { method: 'DELETE' },
  )
}

export function getCollectionDocuments(collectionId: string) {
  return apiRequest<Document[]>(`/api/collections/${collectionId}/documents`)
}

export function addDocumentToCollection(
  collectionId: string,
  documentId: string,
) {
  return apiRequest<{ message: string }>(
    `/api/collections/${collectionId}/documents`,
    {
      method: 'POST',
      body: JSON.stringify({ document_id: documentId }),
    },
  )
}

export function removeDocumentFromCollection(
  collectionId: string,
  documentId: string,
) {
  return apiRequest<{ message: string }>(
    `/api/collections/${collectionId}/documents/${documentId}`,
    { method: 'DELETE' },
  )
}
