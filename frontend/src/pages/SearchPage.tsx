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
  ChevronDown,
  ChevronUp,
  Play,
} from 'lucide-react'

import {
  searchDocuments,
  getDocumentMatches,
  type DocumentSearchResult,
  type DocumentMatchResult,
} from '../lib/search'

import { getDocumentContent } from '../lib/documents'

function formatTimestamp(seconds: number) {
  const total = Math.floor(seconds)
  const minutes = Math.floor(total / 60)
  const remaining = total % 60
  const hours = Math.floor(minutes / 60)

  return hours > 0
    ? `${hours}:${String(minutes % 60).padStart(2, '0')}:${String(remaining).padStart(2, '0')}`
    : `${minutes}:${String(remaining).padStart(2, '0')}`
}

function getDomain(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

export default function SearchPage() {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<DocumentSearchResult[]>([])
  const [expandedDocumentId, setExpandedDocumentId] = useState<string | null>(null)

  const [matches, setMatches] = useState<Record<string, DocumentMatchResult[]>>({})
  const [loadingMatches, setLoadingMatches] = useState<string | null>(null)
  const [matchErrors, setMatchErrors] = useState<Record<string, string>>({})

  const [selectedResult, setSelectedResult] = useState<DocumentSearchResult | null>(null)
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
    setExpandedDocumentId(null)
    setMatches({})
    setMatchErrors({})

    try {
      const data = await searchDocuments(trimmedQuery, 4)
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

  async function toggleMatches(documentId: string) {
    // Collapse if this document is already expanded.
    if (expandedDocumentId === documentId) {
      setExpandedDocumentId(null)
      return
    }

    setExpandedDocumentId(documentId)

    // We already fetched these passages once. Reuse them.
    if (matches[documentId]) return

    setLoadingMatches(documentId)
    setMatchErrors((previous) => ({
      ...previous,
      [documentId]: '',
    }))

    try {
      const data = await getDocumentMatches(documentId, query, 10)

      setMatches((previous) => ({
        ...previous,
        [documentId]: data,
      }))
    } catch (err) {
      setMatchErrors((previous) => ({
        ...previous,
        [documentId]:
          err instanceof Error
            ? err.message
            : 'Could not load matching passages.',
      }))
    } finally {
      setLoadingMatches(null)
    }
  }

  async function openResult(result: DocumentSearchResult) {
    setSelectedResult(result)
    setArticleContent(null)
    setContentError(null)
    setIsLoadingContent(true)

    try {
      const document = await getDocumentContent(result.document_id)

      if (!document.content) {
        setContentError('The document content is not available.')
        return
      }

      setArticleContent(document.content)
    } catch (err) {
      setContentError(
        err instanceof Error ? err.message : 'Failed to load document.',
      )
    } finally {
      setIsLoadingContent(false)
    }
  }

  function goBackToResults() {
    setSelectedResult(null)
  }

  // FULL DOCUMENT READER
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
            <span>DOCUMENT TYPE</span>
            <strong>{selectedResult.content_type}</strong>
          </div>

          <div>
            <span>SOURCE</span>
            <strong>{selectedResult.source_platform}</strong>
          </div>

          <div>
            <span>MATCHING PASSAGES</span>
            <strong>{selectedResult.matched_passages_count}</strong>
          </div>
        </div>

        <section className="detail-content">
          <div className="detail-content-heading">
            <FileText size={18} />
            <div>
              <h2>Full content</h2>
              <p>Extracted content from your saved document.</p>
            </div>
          </div>

          <div className="article-reader">
            {isLoadingContent ? (
              <p>Loading full content...</p>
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
          Open original source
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
          Find saved articles and videos by the ideas they contain,
          not just the words in their titles.
        </p>
      </div>

      <form className="semantic-search-form" onSubmit={handleSearch}>
        <div className="search-field large-search">
          <Search size={19} />

          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Try something like “Vibhishan” or “how aircraft fly”..."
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
        <span>Semantic + keyword search across your saved content</span>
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
          <h3>No matching documents found</h3>
          <p>Try different words or describe the idea in another way.</p>
        </div>
      )}

      {!isSearching && results.length > 0 && (
        <section className="semantic-results">
          <div className="semantic-results-heading">
            <div>
              <h2>Search results</h2>
              <p>
                Documents related to <strong>“{query.trim()}”</strong>
              </p>
            </div>

            <span className="document-count">
              {results.length} DOCUMENTS
            </span>
          </div>

          <div className="semantic-result-list">
            {results.map((result, index) => {
              const isExpanded = expandedDocumentId === result.document_id
              const documentMatches = matches[result.document_id] || []
              const isLoading = loadingMatches === result.document_id
              const matchError = matchErrors[result.document_id]

              return (
                <article
                  className="semantic-result-card"
                  key={result.document_id}
                >
                  <div className="semantic-result-icon">
                    {result.source_platform === 'youtube' ? (
                      <Play size={20} />
                    ) : (
                      <FileText size={20} />
                    )}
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

                    <div className="semantic-result-meta">
                      <span>{result.content_type}</span>
                      <span>
                        {result.matched_passages_count} matching passages
                      </span>
                    </div>

                    <p className="semantic-result-snippet">
                      {result.best_match_snippet}
                    </p>

                    {result.timestamp_url &&
                      result.best_match_start_seconds !== null && (
                        <a
                          className="semantic-result-link"
                          href={result.timestamp_url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          <Play size={14} />
                          Best match at {formatTimestamp(result.best_match_start_seconds)}
                        </a>
                      )}

                    <div className="document-result-actions">
                      <button
                        type="button"
                        className="semantic-result-link"
                        onClick={() => void toggleMatches(result.document_id)}
                      >
                        {isExpanded ? (
                          <>
                            Hide matching passages
                            <ChevronUp size={16} />
                          </>
                        ) : (
                          <>
                            Show matching passages
                            <ChevronDown size={16} />
                          </>
                        )}
                      </button>

                      <button
                        type="button"
                        className="semantic-result-link"
                        onClick={() => void openResult(result)}
                      >
                        Read full content
                        <ArrowUpRight size={15} />
                      </button>
                    </div>

                    {isExpanded && (
                      <div className="matching-passages">
                        <div className="matching-passages-heading">
                          <h4>Matching passages</h4>
                          <span>
                            {documentMatches.length
                              ? `${documentMatches.length} loaded`
                              : 'Loading on demand'}
                          </span>
                        </div>

                        {isLoading && (
                          <div className="search-loading">
                            <LoaderCircle
                              size={17}
                              className="search-spinner"
                            />
                            <span>Finding relevant passages...</span>
                          </div>
                        )}

                        {matchError && (
                          <div className="search-error">
                            <p>{matchError}</p>
                            <button
                              type="button"
                              onClick={() => {
                                setMatches((previous) => {
                                  const next = { ...previous }
                                  delete next[result.document_id]
                                  return next
                                })
                                void toggleMatches(result.document_id)
                              }}
                            >
                              Try again
                            </button>
                          </div>
                        )}

                        {!isLoading &&
                          !matchError &&
                          documentMatches.map((match) => (
                            <div
                              className="matching-passage"
                              key={`${match.document_id}-${match.chunk_index}`}
                            >
                              <div className="matching-passage-topline">
                                <strong>
                                  Passage {match.chunk_index + 1}
                                </strong>
                                <span>
                                  {match.rrf_score.toFixed(4)}
                                </span>
                              </div>

                              <p>{match.snippet}</p>

                              {match.timestamp_url &&
                                match.start_seconds !== null && (
                                  <a
                                    className="semantic-result-link"
                                    href={match.timestamp_url}
                                    target="_blank"
                                    rel="noreferrer"
                                  >
                                    <Play size={14} />
                                    Watch from {formatTimestamp(match.start_seconds)}
                                  </a>
                                )}
                            </div>
                          ))}

                        {!isLoading &&
                          !matchError &&
                          documentMatches.length === 0 && (
                            <p className="matching-passages-empty">
                              No matching passages were found.
                            </p>
                          )}
                      </div>
                    )}
                  </div>
                </article>
              )
            })}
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
            Dachuko will look for relevant passages inside your saved articles and videos.
          </p>
        </div>
      )}
    </section>
  )
}
