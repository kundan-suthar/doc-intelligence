export const CITATION_PREFIX = '#cite-'

/**
 * Turn the backend's [S1] source markers into links the answer can render.
 * Punctuation after a marker moves before it so it can't wrap onto its own line.
 */
export const linkCitations = (text: string) =>
  text
    .replace(/[ \t]*((?:\[S\d+\][ \t]*)*\[S\d+\])([.,;:!?])(?=\s|$)/g, '$2 $1')
    .replace(/\[(S\d+)\]/g, `[$1](${CITATION_PREFIX}$1)`)
