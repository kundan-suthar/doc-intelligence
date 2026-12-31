/** Too little text to tell a citation apart from a chance match. */
const MIN_ROW_LENGTH = 6
const MIN_LINE_LENGTH = 12

/** Compare letters and digits only: spacing and punctuation vary by extractor. */
const normalize = (text: string) =>
  text
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[^\p{L}\p{M}\p{N}]/gu, '')

/**
 * The backend stores a table row as "Header: value" lines, with context lines
 * above. Only the values, in order, appear in the PDF.
 */
function tableRowText(cited: string): string | null {
  const lines = cited.split('\n')
  if (lines.length < 2 || !lines.every((line) => /^[^:]+: /.test(line))) return null
  return lines
    .filter((line) => !/^(Section|Group|Employee group): /.test(line))
    .map((line) => line.slice(line.indexOf(': ') + 2))
    .filter((value) => value !== 'Not specified in source')
    .join(' ')
}

/** Find which of a page's text pieces, in reading order, contain the cited text. */
export function findCitedPieces(pieces: string[], cited: string): number[] {
  const starts: number[] = []
  let page = ''
  for (const piece of pieces) {
    starts.push(page.length)
    page += normalize(piece)
  }

  const found = new Set<number>()
  function mark(text: string, minLength: number): boolean {
    const wanted = normalize(text)
    if (wanted.length < minLength) return false
    const from = page.indexOf(wanted)
    if (from < 0) return false
    const to = from + wanted.length
    starts.forEach((start, index) => {
      const end = starts[index + 1] ?? page.length
      if (start < to && end > from) found.add(index)
    })
    return true
  }

  const row = tableRowText(cited)
  if (!(row && mark(row, MIN_ROW_LENGTH)) && !mark(cited, MIN_LINE_LENGTH)) {
    // The two extractors can order a page differently, so try line by line.
    for (const line of cited.split('\n')) mark(line, MIN_LINE_LENGTH)
  }
  return [...found].sort((a, b) => a - b)
}
