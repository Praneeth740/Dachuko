
import { useMemo, useState } from 'react'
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
  Menu,
  X,
  RefreshCw,
  Trash2,
  AlertCircle,
} from 'lucide-react'
import { useDocuments } from './hooks/useDocuments'
import { useAuth } from './context/AuthContext'
import SearchPage from './pages/SearchPage'
import CollectionsPage from './pages/CollectionsPage'
import './App.css'
import { deleteDocument, reprocessDocument } from './lib/documents'

type Page = 'Library' | 'Search' | 'Collections'

function App() {
  const { user, isLoading } = useAuth()
  if (isLoading) return <main className="auth-loading">Loading your account...</main>
  if (!user) return <Navigate to="/login" replace />
  return <LibraryApp email={user.email} />
}

function LibraryApp({ email }: { email: string }) {
  const [activePage, setActivePage] = useState<Page>('Library')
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

  const displayDocuments = useMemo(() => documents.map((document) => {
    let domain = document.original_url
    try {
      domain = new URL(document.original_url).hostname
    } catch {
      domain = document.original_url
    }

    return {
      id: document.id,
      title: document.title || domain,
      domain: document.original_url,
      category: 'Saved article',
      description: document.error_message ||
        (document.status === 'ready'
          ? 'Article successfully indexed.'
          : document.status === 'failed'
            ? 'Article processing failed.'
            : 'Article is being processed.'),
      status: document.status === 'ready'
        ? 'Indexed'
        : document.status === 'failed'
          ? 'Failed'
          : document.status === 'pending'
            ? 'Pending'
            : 'Processing',
      date: new Date(document.created_at).toLocaleDateString(),
    }
  }), [documents])
  const [url, setUrl] = useState('')
  const [searchQuery, setSearchQuery] = useState('')
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  const filteredDocuments = useMemo(() => {
    const query = searchQuery.toLowerCase().trim()

    if (!query) return displayDocuments

    return displayDocuments.filter((document) =>
      `${document.title} ${document.domain} ${document.category} ${document.description}`
        .toLowerCase()
        .includes(query),
    )
  }, [displayDocuments, searchQuery])

  async function handleSaveUrl(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()

    const trimmedUrl = url.trim()
    if (!trimmedUrl) return

    try {
      await addDocument(trimmedUrl)
      setUrl('')
    } catch {
      // The hook exposes the request error in the Library UI.
    }
  }

  async function handleRetryDocument(documentId: string) {
    try {
      setActionError(null)
      await reprocessDocument(documentId)
      await refreshDocuments()
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : 'Could not retry article',
      )
    }
  }

  async function handleDeleteDocument(documentId: string) {
    const confirmed = window.confirm('Delete this article permanently?')
    if (!confirmed) return

    try {
      setActionError(null)
      await deleteDocument(documentId)
      await refreshDocuments()
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : 'Could not delete article',
      )
    }
  }

  function navigate(page: Page) {
    setActivePage(page)
    setMobileMenuOpen(false)
    setSearchQuery('')
  }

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
          <span>dachuko<span className="brand-period">.</span></span>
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
            <span className="nav-count">{displayDocuments.length}</span>
          </button>

          <button
            className={`nav-item ${activePage === 'Search' ? 'active' : ''}`}
            onClick={() => navigate('Search')}
          >
            <Search size={18} />
            <span>Search</span>
          </button>

          <button
            className={`nav-item ${activePage === 'Collections' ? 'active' : ''}`}
            onClick={() => navigate('Collections')}
          >
            <Layers size={18} />
            <span>Collections</span>
          </button>
        </nav>

        <div className="sidebar-bottom">
          <div className="storage-card">
            <div className="storage-icon"><FileText size={17} /></div>
            <div>
              <strong>Your knowledge base</strong>
              <p>{displayDocuments.length} saved articles</p>
            </div>
          </div>
          <div className="user-profile">
            <div className="avatar">P</div>
            <div className="user-details">
              <strong>{email}</strong>
              <button className="sign-out-button" onClick={() => {
                signOut()
                navigateTo('/login')
              }}>Sign out</button>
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
            <div className="keyboard-hint"><span>⌘</span> K</div>
            <div className="avatar top-avatar">P</div>
          </div>
        </header>

        <div className="page-content">
          {activePage === 'Library' && (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">YOUR KNOWLEDGE SPACE</div>
                  <h1>Your library<span className="heading-period">.</span></h1>
                  <p>Everything worth remembering, all in one place.</p>
                </div>
                <div className="library-total">
                  <strong>{displayDocuments.length.toString().padStart(2, '0')}</strong>
                  <span>ARTICLES SAVED</span>
                </div>
              </section>

              <section className="save-panel">
                <div className="save-panel-icon"><Plus size={20} /></div>
                <div className="save-panel-content">
                  <h2>Save something worth remembering</h2>
                  <p>Drop a URL. We'll take care of the rest.</p>
                  <form className="url-form" onSubmit={handleSaveUrl}>
                    <Link2 size={18} />
                    <input
                      value={url}
                      onChange={(event) => setUrl(event.target.value)}
                      placeholder="Paste an article URL..."
                      aria-label="Article URL"
                    />
                    <button type="submit" disabled={!url.trim() || isSaving}>
                      {isSaving ? 'Saving...' : 'Save article'} <ArrowUpRight size={16} />
                    </button>
                  </form>
                </div>
              </section>

              {error && <p role="alert">{error}</p>}
              {actionError && (
                <p className="library-action-error" role="alert">
                  <AlertCircle size={15} /> {actionError}
                </p>
              )}

              <section className="library-section">
                <div className="section-heading">
                  <div>
                    <h2>Recently saved</h2>
                    <p>A little trail of things you've found interesting.</p>
                  </div>
                  <span className="document-count">{displayDocuments.length} ARTICLES</span>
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
                  <span className="sort-label"><Clock3 size={15} /> Recently added</span>
                </div>

                <div className="document-list">
                  {isLoading && <p>Loading your library...</p>}
                  {!isLoading && filteredDocuments.map((document) => (
                    <article className="document-card" key={document.id}>
                      <div className="document-icon"><FileText size={21} /></div>
                      <div className="document-info">
                        <div className="document-title-row">
                          <h3>{document.title}</h3>
                          <span className={`status ${document.status.toLowerCase()}`}>
                            {document.status === 'Indexed'
                              ? <CheckCircle2 size={13} />
                              : <Clock3 size={13} />}
                            {document.status}
                          </span>
                        </div>
                        <span className="document-domain">{document.domain}</span>
                        <p>{document.description}</p>
                        <div className="document-meta">
                          <span className="category-tag">{document.category}</span>
                          <span>{document.date}</span>
                        </div>
                      </div>
                      <div className="document-actions">
                        {document.status === 'Failed' && (
                          <button
                            className="document-action retry-action"
                            onClick={() => handleRetryDocument(document.id)}
                            title="Retry processing"
                            aria-label="Retry article processing"
                          >
                            <RefreshCw size={16} />
                          </button>
                        )}
                        <button
                          className="document-action delete-action"
                          onClick={() => handleDeleteDocument(document.id)}
                          title="Delete article"
                          aria-label="Delete article"
                        >
                          <Trash2 size={16} />
                        </button>
                      </div>
                    </article>
                  ))}

                  {!isLoading && documents.length === 0 && (
                    <div className="empty-state">
                      <BookOpen size={25} />
                      <h3>Your library is empty</h3>
                      <p>Save an article URL above to get started.</p>
                    </div>
                  )}

                  {!isLoading && documents.length > 0 && filteredDocuments.length === 0 && (
                    <div className="empty-state">
                      <Search size={25} />
                      <h3>No matching articles</h3>
                      <p>Try a different search term.</p>
                    </div>
                  )}
                </div>
              </section>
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
