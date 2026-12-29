import { useCallback, useEffect, useState } from 'react'
import {
  getDocuments,
  saveDocument as createDocument,
  type Document,
} from '../lib/documents'

export function useDocuments() {
  const [documents, setDocuments] = useState<Document[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refreshDocuments = useCallback(async () => {
    try {
      setError(null)
      const data = await getDocuments()
      setDocuments(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load documents')
    } finally {
      setIsLoading(false)
    }
  }, [])

  const addDocument = async (url: string) => {
    try {
      setIsSaving(true)
      setError(null)
      // The POST returns the newly created pending document (HTTP 202). Add it
      // immediately so it is visible while background ingestion is running.
      const createdDocument = await createDocument(url)
      setDocuments((current) => [
        createdDocument,
        ...current.filter((document) => document.id !== createdDocument.id),
      ])
      await refreshDocuments()
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Could not save URL'
      setError(message)
      throw err
    } finally {
      setIsSaving(false)
    }
  }

  useEffect(() => {
    refreshDocuments()
  }, [refreshDocuments])

  useEffect(() => {
    const hasPendingDocuments = documents.some(
      (document) =>
        document.status === 'pending' ||
        document.status === 'processing',
    )

    if (!hasPendingDocuments) return

    const interval = window.setInterval(() => {
      refreshDocuments()
    }, 3000)

    return () => window.clearInterval(interval)
  }, [documents, refreshDocuments])

  return {
    documents,
    isLoading,
    isSaving,
    error,
    addDocument,
    refreshDocuments,
  }
}
