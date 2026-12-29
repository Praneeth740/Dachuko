import { useEffect, useMemo, useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import {
  BookOpen,
  Search,
  Layers,
  Plus,
  Link2,
  MoreHorizontal,
  Clock3,
  CheckCircle2,
  FileText,
  ArrowUpRight,
  ArrowLeft,
  Menu,
  X,
  RefreshCw,
  Trash2,
  AlertCircle,
  FolderPlus,
  ExternalLink,
} from 'lucide-react'

import { useDocuments } from './hooks/useDocuments'
import { useAuth } from './context/AuthContext'
import SearchPage from './pages/SearchPage'
import CollectionsPage from './pages/CollectionsPage'
import {
  deleteDocument,
  reprocessDocument,
  getDocumentContent,
  type Document,
} from './lib/documents'
import {
  getCollections,
  addDocumentToCollection,
  type Collection,
} from './lib/collections'

import './App.css'

type Page = 'Library' | 'Search' | 'Collections'
type StatusFilter = 'all' | 'ready' | 'processing' | 'failed'
type SortOrder = 'newest' | 'oldest' | 'title'

function getDomain(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

function App() {
  const { user, isLoading } = useAuth()

  if (isLoading) {
    return <main className="auth-loading">Loading your account...</main>
  }

  if (!user) return <Navigate to="/login" replace />

  return <LibraryApp email={user.email} />
}

function LibraryApp({ email }: { email: string }) {
  const [activePage, setActivePage] = useState<Page>('Library')
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  const { signOut } = useAuth()
  const navigateTo = useNavigate()

  const {
    documents,
    isLoading,
    isSaving,
    error,
    addDocument,
    refreshDocuments,
  } = useDocuments()

  const [url, setUrl] = useState('')
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [sortOrder, setSortOrder] = useState<SortOrder>('newest')

  const [actionError, setActionError] = useState<string | null>(null)
  const [retryingId, setRetryingId] = useState<string | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)

  // Article reader state
  const [selectedArticle, setSelectedArticle] = useState<Document | null>(null)
  const [articleContent, setArticleContent] = useState<string | null>(null)
  const [isLoadingArticle, setIsLoadingArticle] = useState(false)
  const [articleError, setArticleError] = useState<string | null>(null)

  // Collection assignment state
  const [collections, setCollections] = useState<Collection[]>([])
  const [addingToCollectionFor, setAddingToCollectionFor] =
    useState<string | null>(null)
  const [selectedCollectionId, setSelectedCollectionId] = useState('')
  const [isAddingToCollection, setIsAddingToCollection] = useState(false)

  useEffect(() => {
    getCollections()
      .then(setCollections)
      .catch(() => {
        // Collection loading should not block the Library.
      })
  }, [])

  const filteredDocuments = useMemo(() => {
    const query = searchQuery.toLowerCase().trim()

    const filtered = documents.filter((document) => {
      const matchesQuery =
        !query ||
        `${document.title || ''} ${document.original_url} ${
          document.error_message || ''
        }`
          .toLowerCase()
          .includes(query)

      const matchesStatus =
        statusFilter === 'all' ||
        (statusFilter === 'ready' && document.status === 'ready') ||
        (statusFilter === 'failed' && document.status === 'failed') ||
        (statusFilter === 'processing' &&
          ['pending', 'processing'].includes(document.status))

      return matchesQuery && matchesStatus
    })

    return [...filtered].sort((a, b) => {
      if (sortOrder === 'title') {
        return (a.title || a.original_url).localeCompare(
          b.title || b.original_url,
        )
      }

      const dateA = new Date(a.created_at).getTime()
      const dateB = new Date(b.created_at).getTime()

      return sortOrder === 'newest' ? dateB - dateA : dateA - dateB
    })
  }, [documents, searchQuery, statusFilter, sortOrder])

  async function handleSaveUrl(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()

    const trimmedUrl = url.trim()
    if (!trimmedUrl) return

    try {
      await addDocument(trimmedUrl)
      setUrl('')
      setStatusFilter('all')
      setSearchQuery('')
    } catch {
      // The useDocuments hook exposes the error.
    }
  }

  async function handleRetryDocument(documentId: string) {
    try {
      setActionError(null)
      setRetryingId(documentId)

      await reprocessDocument(documentId)
      await refreshDocuments()
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : 'Could not retry article.',
      )
    } finally {
      setRetryingId(null)
    }
  }

  async function handleDeleteDocument(document: Document) {
    const confirmed = window.confirm(
      `Delete "${document.title || getDomain(document.original_url)}" permanently?`,
    )

    if (!confirmed) return

    try {
      setActionError(null)
      setDeletingId(document.id)

      await deleteDocument(document.id)

      if (selectedArticle?.id === document.id) {
        closeArticle()
      }

      await refreshDocuments()
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : 'Could not delete article.',
      )
    } finally {
      setDeletingId(null)
    }
  }

  async function openArticle(document: Document) {
    setSelectedArticle(document)
    setArticleContent(null)
    setArticleError(null)
    setIsLoadingArticle(true)

    try {
      const result = await getDocumentContent(document.id)

      if (!result.content) {
        setArticleError('No extracted article content is available yet.')
      } else {
        setArticleContent(result.content)
      }
    } catch (err) {
      setArticleError(
        err instanceof Error ? err.message : 'Could not load this article.',
      )
    } finally {
      setIsLoadingArticle(false)
    }
  }

  function closeArticle() {
    setSelectedArticle(null)
    setArticleContent(null)
    setArticleError(null)
  }
async function openCollectionPicker(documentId: string) {
  setAddingToCollectionFor(
    addingToCollectionFor === documentId ? null : documentId,
  )
  setSelectedCollectionId('')

  try {
    const latestCollections = await getCollections()
    setCollections(latestCollections)
  } catch (err) {
    setActionError(
      err instanceof Error ? err.message : 'Could not load collections.',
    )
  }
}

  async function handleAddToCollection(documentId: string) {
    if (!selectedCollectionId) return

    try {
      setActionError(null)
      setIsAddingToCollection(true)

      await addDocumentToCollection(selectedCollectionId, documentId)

      setAddingToCollectionFor(null)
      setSelectedCollectionId('')
    } catch (err) {
      setActionError(
        err instanceof Error
          ? err.message
          : 'Could not add article to collection.',
      )
    } finally {
      setIsAddingToCollection(false)
    }
  }

  function navigate(page: Page) {
    setActivePage(page)
    setMobileMenuOpen(false)
    setSearchQuery('')
    closeArticle()
    setAddingToCollectionFor(null)
  }

  const indexedCount = documents.filter(
    (document) => document.status === 'ready',
  ).length

  const failedCount = documents.filter(
    (document) => document.status === 'failed',
  ).length

  const processingCount = documents.filter((document) =>
    ['pending', 'processing'].includes(document.status),
  ).length

  return (
    <div className="app-shell">
      {mobileMenuOpen && (
        <button
          className="mobile-overlay"
          aria-label="Close navigation"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      <aside className={`sidebar ${mobileMenuOpen ? 'sidebar-open' : ''}`}>
        <div className="brand">
          <div className="brand-icon">
            <BookOpen size={21} strokeWidth={2.2} />
          </div>

          <span>
            dachuko<span className="brand-period">.</span>
          </span>

          <button
            className="mobile-close"
            aria-label="Close navigation"
            onClick={() => setMobileMenuOpen(false)}
          >
            <X size={19} />
          </button>
        </div>

        <div className="workspace-label">WORKSPACE</div>

        <nav className="navigation">
          <button
            className={`nav-item ${activePage === 'Library' ? 'active' : ''}`}
            onClick={() => navigate('Library')}
          >
            <BookOpen size={18} />
            <span>Library</span>
            <span className="nav-count">{documents.length}</span>
          </button>

          <button
            className={`nav-item ${activePage === 'Search' ? 'active' : ''}`}
            onClick={() => navigate('Search')}
          >
            <Search size={18} />
            <span>Search</span>
          </button>

          <button
            className={`nav-item ${
              activePage === 'Collections' ? 'active' : ''
            }`}
            onClick={() => navigate('Collections')}
          >
            <Layers size={18} />
            <span>Collections</span>
          </button>
        </nav>

        <div className="sidebar-bottom">
          <div className="storage-card">
            <div className="storage-icon">
              <FileText size={17} />
            </div>

            <div>
              <strong>Your knowledge base</strong>
              <p>{documents.length} saved items</p>
            </div>
          </div>

          <div className="user-profile">
            <div className="avatar">P</div>

            <div className="user-details">
              <strong>{email}</strong>
              <button
                className="sign-out-button"
                onClick={() => {
                  signOut()
                  navigateTo('/login')
                }}
              >
                Sign out
              </button>
            </div>

            <MoreHorizontal size={19} className="profile-more" />
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <button
            className="mobile-menu"
            aria-label="Open navigation"
            onClick={() => setMobileMenuOpen(true)}
          >
            <Menu size={21} />
          </button>

          <div className="breadcrumb">
            Workspace <span>/</span> <strong>{activePage}</strong>
          </div>

          <div className="topbar-right">
            <div className="keyboard-hint">
              <span>⌘</span> K
            </div>
            <div className="avatar top-avatar">P</div>
          </div>
        </header>

        <div className="page-content">
          {activePage === 'Library' && (
            <>
              {selectedArticle ? (
                <section className="library-reader">
                  <button
                    className="detail-back-button"
                    onClick={closeArticle}
                  >
                    <ArrowLeft size={16} />
                    Back to library
                  </button>

                  <div className="detail-heading">
                    <div className="detail-icon">
                      <BookOpen size={24} />
                    </div>

                    <div className="eyebrow">YOUR KNOWLEDGE BASE</div>

                    <h1>
                      {selectedArticle.title ||
                        getDomain(selectedArticle.original_url)}
                      <span className="heading-period">.</span>
                    </h1>

                    <a
                      className="detail-source"
                      href={selectedArticle.original_url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {getDomain(selectedArticle.original_url)}
                      <ExternalLink size={13} />
                    </a>
                  </div>

                  <section className="detail-content">
                    <div className="detail-content-heading">
                      <FileText size={18} />
                      <div>
                        <h2>Full article</h2>
                        <p>Extracted content from your saved document.</p>
                      </div>
                    </div>

                    <div className="article-reader">
                      {isLoadingArticle ? (
                        <p>Loading full article...</p>
                      ) : articleError ? (
                        <p className="search-error">{articleError}</p>
                      ) : (
                        <article className="article-content">
                          {articleContent}
                        </article>
                      )}
                    </div>
                  </section>

                  <a
                    className="detail-open-original"
                    href={selectedArticle.original_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Read original article
                    <ArrowUpRight size={17} />
                  </a>
                </section>
              ) : (
                <>
                  <section className="page-heading">
                    <div>
                      <div className="eyebrow">YOUR KNOWLEDGE SPACE</div>
                      <h1>
                        Your library<span className="heading-period">.</span>
                      </h1>
                      <p>
                        Everything worth remembering, all in one place.
                      </p>
                    </div>

                    <div className="library-total">
                      <strong>
                        {documents.length.toString().padStart(2, '0')}
                      </strong>
                      <span>ITEMS SAVED</span>
                    </div>
                  </section>

                  <section className="save-panel">
                    <div className="save-panel-icon">
                      <Plus size={20} />
                    </div>

                    <div className="save-panel-content">
                      <h2>Save anything worth remembering</h2>
                      <p>Articles, videos, Reels, posts — drop a link.</p>

                      <form className="url-form" onSubmit={handleSaveUrl}>
                        <Link2 size={18} />

                        <input
                          value={url}
                          onChange={(event) => setUrl(event.target.value)}
                          placeholder="Paste any link — YouTube, Instagram, Reddit..."
                          aria-label="Link to save"
                        />

                        <button
                          type="submit"
                          disabled={!url.trim() || isSaving}
                        >
                          {isSaving ? 'Saving...' : 'Save to Dachuko'}
                          <ArrowUpRight size={16} />
                        </button>
                      </form>
                    </div>
                  </section>

                  {error && (
                    <p className="library-action-error" role="alert">
                      <AlertCircle size={15} /> {error}
                    </p>
                  )}

                  {actionError && (
                    <p className="library-action-error" role="alert">
                      <AlertCircle size={15} /> {actionError}
                    </p>
                  )}

                  <section className="library-section">
                    <div className="section-heading">
                      <div>
                        <h2>Your saved items</h2>
                        <p>
                          Browse, organise, and revisit what you've saved.
                        </p>
                      </div>

                      <span className="document-count">
                        {filteredDocuments.length} OF {documents.length}{' '}
                        ITEMS
                      </span>
                    </div>

                    <div className="library-stats">
                      <button
                        className={`library-stat ${
                          statusFilter === 'all' ? 'selected' : ''
                        }`}
                        onClick={() => setStatusFilter('all')}
                      >
                        <strong>{documents.length}</strong>
                        <span>All items</span>
                      </button>

                      <button
                        className={`library-stat ${
                          statusFilter === 'ready' ? 'selected' : ''
                        }`}
                        onClick={() => setStatusFilter('ready')}
                      >
                        <strong>{indexedCount}</strong>
                        <span>Indexed</span>
                      </button>

                      <button
                        className={`library-stat ${
                          statusFilter === 'processing' ? 'selected' : ''
                        }`}
                        onClick={() => setStatusFilter('processing')}
                      >
                        <strong>{processingCount}</strong>
                        <span>Processing</span>
                      </button>

                      <button
                        className={`library-stat ${
                          statusFilter === 'failed' ? 'selected' : ''
                        }`}
                        onClick={() => setStatusFilter('failed')}
                      >
                        <strong>{failedCount}</strong>
                        <span>Failed</span>
                      </button>
                    </div>

                    <div className="library-toolbar">
                      <div className="search-field">
                        <Search size={17} />
                        <input
                          value={searchQuery}
                          onChange={(event) => setSearchQuery(event.target.value)}
                          placeholder="Filter your library..."
                          aria-label="Filter library"
                        />
                      </div>

                      <select
                        className="library-select"
                        value={sortOrder}
                        onChange={(event) =>
                          setSortOrder(event.target.value as SortOrder)
                        }
                        aria-label="Sort saved items"
                      >
                        <option value="newest">Recently added</option>
                        <option value="oldest">Oldest first</option>
                        <option value="title">Title A–Z</option>
                      </select>
                    </div>

                    <div className="document-list">
                      {isLoading && <p>Loading your library...</p>}

                      {!isLoading &&
                        filteredDocuments.map((document) => {
                          const statusLabel =
                            document.status === 'ready'
                              ? 'Indexed'
                              : document.status === 'saved'
                                ? 'Saved'
                              : document.status === 'failed'
                                ? 'Failed'
                                : document.status === 'pending'
                                  ? 'Pending'
                                  : 'Processing'

                          return (
                            <article
                              className="document-card"
                              key={document.id}
                            >
                              <div className="document-icon">
                                <FileText size={21} />
                              </div>

                              <div className="document-info">
                                <div className="document-title-row">
                                  <button
                                    className="document-title-button"
                                    onClick={() => openArticle(document)}
                                    disabled={document.status !== 'ready'}
                                    title={
                                      document.status === 'ready'
                                        ? 'Read saved article'
                                        : 'Content is not available to read yet'
                                    }
                                  >
                                    {document.title ||
                                      getDomain(document.original_url)}
                                  </button>

                                  <span
                                    className={`status ${statusLabel.toLowerCase()}`}
                                  >
                                    {statusLabel === 'Indexed' ||
                                    statusLabel === 'Saved' ? (
                                      <CheckCircle2 size={13} />
                                    ) : (
                                      <Clock3 size={13} />
                                    )}
                                    {statusLabel}
                                  </span>
                                </div>

                                <span className="document-domain">
                                  {document.original_url}
                                </span>

                                <p>
                                  {document.error_message ||
                                    (document.status === 'ready'
                                      ? 'Content successfully indexed.'
                                      : document.status === 'saved'
                                        ? 'Link saved successfully.'
                                      : document.status === 'failed'
                                        ? 'Content processing failed.'
                                        : 'Content is being processed.')}
                                </p>

                                <div className="document-meta">
                                  <span className="category-tag">
                                    {document.source_platform} ·{' '}
                                    {document.content_type}
                                  </span>
                                  <span>
                                    {new Date(
                                      document.created_at,
                                    ).toLocaleDateString()}
                                  </span>
                                </div>

                                {addingToCollectionFor === document.id && (
                                  <div className="library-collection-picker">
                                    <select
                                      value={selectedCollectionId}
                                      onChange={(event) =>
                                        setSelectedCollectionId(
                                          event.target.value,
                                        )
                                      }
                                      aria-label="Choose a collection"
                                    >
                                      <option value="">
                                        Choose a collection...
                                      </option>
                                      {collections.map((collection) => (
                                        <option
                                          key={collection.id}
                                          value={collection.id}
                                        >
                                          {collection.name}
                                        </option>
                                      ))}
                                    </select>

                                    <button
                                      type="button"
                                      disabled={
                                        !selectedCollectionId ||
                                        isAddingToCollection
                                      }
                                      onClick={() =>
                                        handleAddToCollection(document.id)
                                      }
                                    >
                                      {isAddingToCollection
                                        ? 'Adding...'
                                        : 'Add'}
                                    </button>

                                    <button
                                      type="button"
                                      className="picker-cancel"
                                      onClick={() => {
                                        setAddingToCollectionFor(null)
                                        setSelectedCollectionId('')
                                      }}
                                    >
                                      Cancel
                                    </button>
                                  </div>
                                )}
                              </div>

                              <div className="document-actions">
                                <button
                                  className="document-action collection-action"
                                  onClick={() => void openCollectionPicker(document.id)}
                                  title="Add to collection"
                                  aria-label="Add article to collection"
                                >
                                  <FolderPlus size={16} />
                                </button>

                                {document.status === 'failed' && (
                                  <button
                                    className="document-action retry-action"
                                    onClick={() =>
                                      handleRetryDocument(document.id)
                                    }
                                    disabled={retryingId === document.id}
                                    title="Retry processing"
                                    aria-label="Retry article processing"
                                  >
                                    <RefreshCw
                                      size={16}
                                      className={
                                        retryingId === document.id
                                          ? 'action-spinner'
                                          : ''
                                      }
                                    />
                                  </button>
                                )}

                                <button
                                  className="document-action delete-action"
                                  onClick={() =>
                                    handleDeleteDocument(document)
                                  }
                                  disabled={deletingId === document.id}
                                  title="Delete article"
                                  aria-label="Delete article"
                                >
                                  {deletingId === document.id ? (
                                    <span className="action-dots">...</span>
                                  ) : (
                                    <Trash2 size={16} />
                                  )}
                                </button>
                              </div>
                            </article>
                          )
                        })}

                      {!isLoading && documents.length === 0 && (
                        <div className="empty-state">
                          <BookOpen size={25} />
                          <h3>Your library is empty</h3>
                          <p>
                            Save an article, video, Reel, or any interesting link above.
                          </p>
                        </div>
                      )}

                      {!isLoading &&
                        documents.length > 0 &&
                        filteredDocuments.length === 0 && (
                          <div className="empty-state">
                            <Search size={25} />
                            <h3>No matching items</h3>
                            <p>
                              Try another search term or change the status
                              filter.
                            </p>
                            <button
                              type="button"
                              onClick={() => {
                                setSearchQuery('')
                                setStatusFilter('all')
                              }}
                            >
                              Clear filters
                            </button>
                          </div>
                        )}
                    </div>
                  </section>
                </>
              )}
            </>
          )}

          {activePage === 'Search' && <SearchPage />}
          {activePage === 'Collections' && <CollectionsPage />}
        </div>
      </main>
    </div>
  )
}

export default App
