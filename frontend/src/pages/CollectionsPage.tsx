
import { useEffect, useState } from 'react'

import {
  getCollections,
  createCollection,
  renameCollection,
  deleteCollection,
  getCollectionDocuments,
  addDocumentToCollection,
  removeDocumentFromCollection,
} from '../lib/collections'

import type { Collection } from '../lib/collections'
import { getDocuments } from '../lib/documents'
import type { Document } from '../lib/documents'

export default function CollectionsPage() {
  const [collections, setCollections] = useState<Collection[]>([])
  const [selectedCollection, setSelectedCollection] =
    useState<Collection | null>(null)

  const [collectionDocuments, setCollectionDocuments] =
    useState<Document[]>([])

  const [allDocuments, setAllDocuments] = useState<Document[]>([])
  const [articleCounts, setArticleCounts] = useState<Record<string, number>>({})

  const [newCollectionName, setNewCollectionName] = useState('')
  const [selectedDocumentId, setSelectedDocumentId] = useState('')
  const [documentSearch, setDocumentSearch] = useState('')

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const availableDocuments = allDocuments.filter((document) => {
    const alreadyAdded = collectionDocuments.some(
      (item) => item.id === document.id,
    )

    const query = documentSearch.toLowerCase().trim()
    const title = (document.title || '').toLowerCase()
    const url = document.original_url.toLowerCase()

    return (
      !alreadyAdded &&
      query.length > 0 &&
      (title.includes(query) || url.includes(query))
    )
  })

  async function loadCollections() {
    try {
      setLoading(true)
      setError(null)

      const [collectionData, documentData] = await Promise.all([
        getCollections(),
        getDocuments(),
      ])

      setCollections(collectionData)
      setAllDocuments(documentData)

      // Fetch article counts for every collection.
      const countResults = await Promise.all(
        collectionData.map(async (collection) => {
          const documents = await getCollectionDocuments(collection.id)
          return [collection.id, documents.length] as const
        }),
      )

      setArticleCounts(Object.fromEntries(countResults))
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to load collections.',
      )
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadCollections()
  }, [])

  async function openCollection(collection: Collection) {
    setSelectedCollection(collection)
    setCollectionDocuments([])
    setDocumentSearch('')
    setSelectedDocumentId('')
    setError(null)

    try {
      const documents = await getCollectionDocuments(collection.id)
      setCollectionDocuments(documents)
      setArticleCounts((previous) => ({
        ...previous,
        [collection.id]: documents.length,
      }))
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to load articles.',
      )
    }
  }

  async function handleCreateCollection(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault()

    const name = newCollectionName.trim()
    if (!name) return

    try {
      setError(null)

      const created = await createCollection(name)

      setCollections((previous) => [created, ...previous])
      setArticleCounts((previous) => ({
        ...previous,
        [created.id]: 0,
      }))
      setNewCollectionName('')

      await openCollection(created)
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to create collection.',
      )
    }
  }

  async function handleRenameCollection(collection: Collection) {
    const newName = window.prompt(
      'Enter the new collection name:',
      collection.name,
    )

    if (newName === null) return

    const trimmedName = newName.trim()

    if (!trimmedName) {
      setError('Collection name cannot be empty.')
      return
    }

    try {
      setError(null)

      const updated = await renameCollection(collection.id, trimmedName)

      setCollections((previous) =>
        previous.map((item) =>
          item.id === collection.id ? updated : item,
        ),
      )

      if (selectedCollection?.id === collection.id) {
        setSelectedCollection(updated)
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to rename collection.',
      )
    }
  }

  async function handleDeleteCollection(collection: Collection) {
    const confirmed = window.confirm(
      `Delete "${collection.name}"? The saved articles themselves will not be deleted.`,
    )

    if (!confirmed) return

    try {
      setError(null)

      await deleteCollection(collection.id)

      setCollections((previous) =>
        previous.filter((item) => item.id !== collection.id),
      )

      setArticleCounts((previous) => {
        const updated = { ...previous }
        delete updated[collection.id]
        return updated
      })

      if (selectedCollection?.id === collection.id) {
        setSelectedCollection(null)
        setCollectionDocuments([])
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to delete collection.',
      )
    }
  }

  async function handleAddDocument() {
    if (!selectedCollection || !selectedDocumentId) return

    try {
      setError(null)

      await addDocumentToCollection(
        selectedCollection.id,
        selectedDocumentId,
      )

      const updated = await getCollectionDocuments(selectedCollection.id)

      setCollectionDocuments(updated)
      setArticleCounts((previous) => ({
        ...previous,
        [selectedCollection.id]: updated.length,
      }))

      setSelectedDocumentId('')
      setDocumentSearch('')
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to add article.',
      )
    }
  }

  async function handleRemoveDocument(documentId: string) {
    if (!selectedCollection) return

    try {
      setError(null)

      await removeDocumentFromCollection(
        selectedCollection.id,
        documentId,
      )

      setCollectionDocuments((previous) =>
        previous.filter((document) => document.id !== documentId),
      )

      setArticleCounts((previous) => ({
        ...previous,
        [selectedCollection.id]: Math.max(
          0,
          (previous[selectedCollection.id] || 0) - 1,
        ),
      }))
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to remove article.',
      )
    }
  }

  if (loading) {
    return <div className="collections-page">Loading collections...</div>
  }

  return (
    <main className="collections-page">
      <header className="collections-header">
        <div>
          <h1>Collections</h1>
          <p>Organise your saved articles into collections.</p>
        </div>
      </header>

      {error && <p className="collections-error">{error}</p>}

      <form
        className="create-collection-form"
        onSubmit={handleCreateCollection}
      >
        <input
          type="text"
          placeholder="Enter collection name..."
          value={newCollectionName}
          onChange={(event) => setNewCollectionName(event.target.value)}
        />

        <button type="submit" disabled={!newCollectionName.trim()}>
          Create collection
        </button>
      </form>

      <section className="collections-list">
        <h2>Your collections</h2>

        {collections.length === 0 ? (
          <div className="collections-empty">
            <h3>No collections yet</h3>
            <p>Create your first collection to organise your saved articles.</p>
          </div>
        ) : (
          <div className="collection-grid">
            {collections.map((collection) => (
              <div
                key={collection.id}
                className={`collection-card ${
                  selectedCollection?.id === collection.id ? 'selected' : ''
                }`}
              >
                <button
                  type="button"
                  className="collection-card-open"
                  onClick={() => openCollection(collection)}
                >
                  <h3>{collection.name}</h3>
                  <span>
                    {articleCounts[collection.id] ?? 0}{' '}
                    {(articleCounts[collection.id] ?? 0) === 1
                      ? 'article'
                      : 'articles'}
                  </span>
                  <span className="collection-open-label">
                    Open collection →
                  </span>
                </button>

                <div className="collection-card-actions">
                  <button
                    type="button"
                    onClick={() => handleRenameCollection(collection)}
                  >
                    Rename
                  </button>

                  <button
                    type="button"
                    className="delete-collection-button"
                    onClick={() => handleDeleteCollection(collection)}
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {selectedCollection && (
        <section className="collection-detail">
          <h2>{selectedCollection.name}</h2>

          <div className="add-document-controls">
            <div className="article-picker">
              <input
                type="text"
                placeholder="Search your saved articles..."
                value={documentSearch}
                onChange={(event) => {
                  setDocumentSearch(event.target.value)
                  setSelectedDocumentId('')
                }}
              />

              {documentSearch.trim() && (
                <div className="article-search-results">
                  {availableDocuments.length > 0 ? (
                    availableDocuments.map((document) => (
                      <button
                        type="button"
                        key={document.id}
                        className={`article-search-option ${
                          selectedDocumentId === document.id ? 'selected' : ''
                        }`}
                        onClick={() => {
                          setSelectedDocumentId(document.id)
                          setDocumentSearch(
                            document.title || document.original_url,
                          )
                        }}
                      >
                        <strong>
                          {document.title || 'Untitled article'}
                        </strong>
                        <span>{document.original_url}</span>
                      </button>
                    ))
                  ) : (
                    <p className="article-search-empty">
                      No matching saved articles found.
                    </p>
                  )}
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={handleAddDocument}
              disabled={!selectedDocumentId}
            >
              Add article
            </button>
          </div>

          {collectionDocuments.length === 0 ? (
            <div className="collection-empty">
              <h3>This collection is empty</h3>
              <p>Search for one of your saved articles above to add it here.</p>
            </div>
          ) : (
            <div className="collection-documents">
              {collectionDocuments.map((document) => (
                <article
                  className="collection-document"
                  key={document.id}
                >
                  <div>
                    <h3>{document.title || 'Untitled article'}</h3>
                    <a
                      href={document.original_url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {document.original_url}
                    </a>
                  </div>

                  <button
                    type="button"
                    onClick={() => handleRemoveDocument(document.id)}
                  >
                    Remove
                  </button>
                </article>
              ))}
            </div>
          )}
        </section>
      )}
    </main>
  )
}
