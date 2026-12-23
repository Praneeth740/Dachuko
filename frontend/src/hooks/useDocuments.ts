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
      setError(
        err instanceof Error ? err.message : 'Could not load documents'
      )
    } finally {
      setIsLoading(false)
    }
  }, [])

  const addDocument = async (url: string) => {
    try {
      setIsSaving(true)
      setError(null)

      const createdDocument = await createDocument(url)

      setDocuments((current) => [
        createdDocument,
        ...current.filter(
          (document) => document.id !== createdDocument.id
        ),
      ])

      await refreshDocuments()
    } catch (err) {
      const message =
        err instanceof Error ? err.message : 'Could not save URL'

      setError(message)
      throw err
    } finally {
      setIsSaving(false)
    }
  }

  useEffect(() => {
    refreshDocuments()
  }, [refreshDocuments])

  // NEW: Check whether any documents are still processing
  const hasProcessingDocuments = documents.some(
    (document) =>
      document.status === 'pending' ||
      document.status === 'processing'
  )
  // NEW: Automatically refresh documents while processing
  useEffect(() => {
    if (!hasProcessingDocuments || isSaving) return

    let cancelled = false
    let timeoutId: number

    const poll = async () => {
      await refreshDocuments()

      if (!cancelled) {
        timeoutId = window.setTimeout(poll, 3000)
      }
    }

    timeoutId = window.setTimeout(poll, 3000)

    return () => {
      cancelled = true
      window.clearTimeout(timeoutId)
    }
  }, [hasProcessingDocuments, isSaving, refreshDocuments])

  return {
    documents,
    isLoading,
    isSaving,
    error,
    addDocument,
    refreshDocuments,
  }
}