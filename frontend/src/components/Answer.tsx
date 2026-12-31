import Markdown, { defaultUrlTransform } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { CITATION_PREFIX, linkCitations } from '../lib/citations'
import type { ChatMessage, Citation } from '../lib/types'

interface Props {
  message: ChatMessage
  onOpenCitation: (citation: Citation) => void
}

export function Answer({ message, onOpenCitation }: Props) {
  return (
    <div className="answer">
      <Markdown
        remarkPlugins={[remarkGfm]}
        urlTransform={defaultUrlTransform}
        // Answers quote untrusted PDFs: never load images they point to.
        disallowedElements={['img']}
        components={{
          a({ href = '', children }) {
            if (!href.startsWith(CITATION_PREFIX))
              return (
                <a href={href} target="_blank" rel="noopener noreferrer nofollow">
                  {children}
                </a>
              )
            const sourceId = href.slice(CITATION_PREFIX.length)
            const citation = message.citations.find((c) => c.sourceId === sourceId)
            // Page numbers arrive after the answer text.
            if (citation?.page == null) return <span className="cite pending">source</span>
            return (
              <button
                type="button"
                className="cite"
                aria-label={`Go to page ${citation.page}`}
                onClick={() => onOpenCitation(citation)}
              >
                p. {citation.page}
              </button>
            )
          },
        }}
      >
        {linkCitations(message.text)}
      </Markdown>
    </div>
  )
}
