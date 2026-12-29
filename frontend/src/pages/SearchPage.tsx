
import { useState } from 'react'
import {
  Search,
  FileText,
  ArrowUpRight,
  ArrowLeft,
  LoaderCircle,
  Sparkles,
  ExternalLink,
  BookOpen,
} from 'lucide-react'
import { searchDocuments, type SearchResult } from '../lib/search'
import { getDocumentContent } from '../lib/documents'

function getDomain(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

export default function SearchPage() {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<SearchResult[]>([])
  const [selectedResult, setSelectedResult] = useState<SearchResult | null>(null)
  const [isSearching, setIsSearching] = useState(false)
  const [hasSearched, setHasSearched] = useState(false)
  const [error, setError] = useState('')
  const [articleContent, setArticleContent] = useState<string | null>(null)
  const [isLoadingContent, setIsLoadingContent] = useState(false)
  const [contentError, setContentError] = useState<string | null>(null)

  async function performSearch(searchTerm: string) {
    const trimmedQuery = searchTerm.trim()

    if (!trimmedQuery || isSearching) return

    setIsSearching(true)
    setError('')
    setHasSearched(true)
    setSelectedResult(null)
    setResults([])

    try {
      const data = await searchDocuments(trimmedQuery, 10)
      setResults(data)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Something went wrong while searching.',
      )
    } finally {
      setIsSearching(false)
    }
  }

  function handleSearch(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void performSearch(query)
  }

  function openResult(result: SearchResult) {
    setSelectedResult(result)
  }

  function goBackToResults() {
    setSelectedResult(null)
  }

  // DETAIL VIEW
  if (selectedResult) {
    return (
      <section className="document-detail-page">
        <button
          className="detail-back-button"
          onClick={goBackToResults}
        >
          <ArrowLeft size={16} />
          Back to search results
        </button>

        <div className="detail-heading">
          <div className="detail-icon">
            <BookOpen size={24} />
          </div>

          <div className="eyebrow">YOUR KNOWLEDGE BASE</div>

          <h1>
            {selectedResult.title || getDomain(selectedResult.url)}
            <span className="heading-period">.</span>
          </h1>

          <a
            className="detail-source"
            href={selectedResult.url}
            target="_blank"
            rel="noreferrer"
          >
            {getDomain(selectedResult.url)}
            <ExternalLink size={13} />
          </a>
        </div>

        <div className="detail-metadata">
          <div>
            <span>DOCUMENT ID</span>
            <strong>{selectedResult.document_id.slice(0, 8)}...</strong>
          </div>

          <div>
            <span>PASSAGE</span>
            <strong>{selectedResult.chunk_index + 1}</strong>
          </div>

          <div>
            <span>RELEVANCE SCORE</span>
            <strong>{selectedResult.rrf_score.toFixed(4)}</strong>
          </div>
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
                {isLoadingContent ? (
                  <p>Loading full article...</p>
                ) : contentError ? (
                  <p className="search-error">{contentError}</p>
                ) : (
                  <article className="article-content">
                    {articleContent}
                  </article>
                )}
            </div>
        </section>

        <a
          className="detail-open-original"
          href={selectedResult.url}
          target="_blank"
          rel="noreferrer"
        >
          Read original article
          <ArrowUpRight size={17} />
        </a>
      </section>
    )
  }

  // SEARCH VIEW
  return (
    <section className="semantic-search-page">
      <div className="search-page-heading">
        <div className="placeholder-icon">
          <Search size={25} />
        </div>

        <div className="eyebrow">FIND THE CONNECTION</div>

        <h1>
          Search your knowledge<span className="heading-period">.</span>
        </h1>

        <p>
          Find saved articles by the ideas they contain,
          not just the words in their titles.
        </p>
      </div>

      <form className="semantic-search-form" onSubmit={handleSearch}>
        <div className="search-field large-search">
          <Search size={19} />

          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Try something like “how aircraft fly”..."
            aria-label="Search your knowledge"
          />

          <button type="submit" disabled={!query.trim() || isSearching}>
            {isSearching ? (
              <LoaderCircle size={16} className="search-spinner" />
            ) : (
              'Search'
            )}
          </button>
        </div>
      </form>

      <div className="search-description">
        <Sparkles size={14} />
        <span>Semantic + keyword search across your saved articles</span>
      </div>

      {error && (
        <div className="search-error" role="alert">
          <strong>Search failed</strong>
          <p>{error}</p>
          <button
            type="button"
            onClick={() => void performSearch(query)}
            disabled={isSearching}
          >
            Try again
          </button>
        </div>
      )}

      {isSearching && (
        <div className="search-loading">
          <LoaderCircle size={20} className="search-spinner" />
          <span>Looking through your knowledge base...</span>
        </div>
      )}

      {!isSearching && hasSearched && !error && results.length === 0 && (
        <div className="search-empty">
          <Search size={25} />
          <h3>No matching articles found</h3>
          <p>Try different words or describe the idea in another way.</p>
        </div>
      )}

      {!isSearching && results.length > 0 && (
        <section className="semantic-results">
          <div className="semantic-results-heading">
            <div>
              <h2>Search results</h2>
              <p>
                Articles related to <strong>“{query.trim()}”</strong>
              </p>
            </div>

            <span className="document-count">
              {results.length} RESULTS
            </span>
          </div>

          <div className="semantic-result-list">
            {results.map((result, index) => (
              <article
                className="semantic-result-card"
                key={`${result.document_id}-${result.chunk_index}-${index}`}
              >
                <div className="semantic-result-icon">
                  <FileText size={20} />
                </div>

                <div className="semantic-result-content">
                  <div className="semantic-result-topline">
                    <span className="semantic-result-domain">
                      {getDomain(result.url)}
                    </span>
                    <span className="semantic-result-rank">
                      #{index + 1}
                    </span>
                  </div>

                  <h3>
                    {result.title || getDomain(result.url)}
                  </h3>

                  <p className="semantic-result-snippet">
                    {result.snippet}
                  </p>

                  <div className="semantic-result-meta">
                    <span>Passage {result.chunk_index + 1}</span>
                    <span>
                      Relevance: {result.rrf_score.toFixed(4)}
                    </span>
                  </div>

                  <button
                    className="semantic-result-link"
                    onClick={() => openResult(result)}
                  >
                    View matching passage
                    <ArrowUpRight size={15} />
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}

      {!hasSearched && (
        <div className="search-initial-state">
          <div className="search-initial-icon">
            <Sparkles size={21} />
          </div>

          <h3>Your knowledge has connections.</h3>

          <p>
            Search for a concept, question, or topic.
            Dachuko will look for relevant passages inside your saved articles.
          </p>
        </div>
      )}
    </section>
  )
}

async function openResult(result: SearchResult) {
  setSelectedResult(result)
  setArticleContent(null)
  setContentError(null)
  setIsLoadingContent(true)

  try {
    const document = await getDocumentContent(result.document_id)

    if (!document.content) {
      setContentError('The article content is not available.')
      return
    }

    setArticleContent(document.content)
  } catch (error) {
    setContentError(
      error instanceof Error ? error.message : 'Failed to load article.',
    )
  } finally {
    setIsLoadingContent(false)
  }
}