import { ExternalLink } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { getPdfFile } from '../lib/api'
import type { Doc } from '../lib/types'

export interface PageTarget {
  page: number
  /** The cited text to highlight on that page. */
  text?: string
  /** Increases on every request, so asking for the same page twice still jumps. */
  jump: number
}

// PDF.js is large, so it loads only once a PDF is opened.
const PdfPages = lazy(() => import('./PdfPages'))

export function PdfViewer({ doc, target }: { doc: Doc; target: PageTarget }) {
  const [file, setFile] = useState<{ blob: Blob; url: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let url: string | undefined
    setError(null)
    getPdfFile(doc.id, controller.signal).then(
      (blob) => {
        if (controller.signal.aborted) return
        url = URL.createObjectURL(blob)
        setFile({ blob, url })
      },
      (cause: Error) => {
        if (!controller.signal.aborted) setError(cause.message)
      },
    )
    return () => {
      controller.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [doc.id, attempt])

  const opening = <p className="pdf-message">Opening PDF…</p>
  return (
    <section className="pdf" aria-label="PDF">
      <header>
        <h1 title={doc.name}>{doc.name}</h1>
        {file && (
          <a
            className="icon-button"
            href={file.url}
            target="_blank"
            rel="noreferrer"
            aria-label="Open the PDF in a new tab"
            title="Open in a new tab"
          >
            <ExternalLink size={16} />
          </a>
        )}
      </header>
      {error ? (
        <div className="centered">
          <p>{error}</p>
          <button type="button" className="button" onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </button>
        </div>
      ) : file ? (
        <Suspense fallback={opening}>
          <PdfPages file={file.blob} target={target} />
        </Suspense>
      ) : (
        opening
      )}
    </section>
  )
}
