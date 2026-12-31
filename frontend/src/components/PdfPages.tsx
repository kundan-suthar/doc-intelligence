import { ChevronsLeftRight, Minus, Plus } from 'lucide-react'
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type RefObject,
} from 'react'
import { Document, Page, pdfjs } from 'react-pdf'
import 'react-pdf/dist/Page/AnnotationLayer.css'
import 'react-pdf/dist/Page/TextLayer.css'
import { findCitedPieces } from '../lib/highlight'
import type { PageTarget } from './PdfViewer'

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  'pdfjs-dist/build/pdf.worker.min.mjs',
  import.meta.url,
).toString()

const ASSETS = `${import.meta.env.BASE_URL}pdfjs`
const OPTIONS = {
  cMapUrl: `${ASSETS}/cmaps/`,
  standardFontDataUrl: `${ASSETS}/standard_fonts/`,
  wasmUrl: `${ASSETS}/wasm/`,
  iccUrl: `${ASSETS}/iccs/`,
}
const GAP = 12
const ZOOM_STEPS = [0.5, 0.75, 1, 1.25, 1.5, 2, 3]
/** Pages kept drawn on each side of the visible ones. */
const OVERSCAN = 1

interface Size {
  width: number
  height: number
}

function useWidth(ref: RefObject<HTMLElement | null>) {
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width))
    observer.observe(ref.current!)
    return () => observer.disconnect()
  }, [ref])
  return width
}

export default function PdfPages({ file, target }: { file: Blob; target: PageTarget }) {
  const scroller = useRef<HTMLDivElement>(null)
  const width = useWidth(scroller)
  const [sizes, setSizes] = useState<Size[]>([])
  const [zoom, setZoom] = useState(1)
  const [visible, setVisible] = useState({ first: 0, last: 0, current: 0 })
  const [pageInput, setPageInput] = useState<string | null>(null)
  /** Where the reader is: a page, and how far down it as a share of its height. */
  const position = useRef({ page: 0, share: 0 })
  const handledJump = useRef(-1)
  /** The jump whose highlighted text still has to be scrolled into view. */
  const revealJump = useRef(-1)

  const widest = Math.max(1, ...sizes.map((size) => size.width))
  const scale = sizes.length && width ? ((width - 2 * GAP) / widest) * zoom : 0
  const tops = useMemo(() => {
    let top = GAP
    return sizes.map((size) => {
      const own = top
      top += size.height * scale + GAP
      return own
    })
  }, [sizes, scale])
  const last = sizes.length - 1
  const totalHeight = last < 0 ? 0 : tops[last]! + sizes[last]!.height * scale + GAP

  const readPosition = useCallback(() => {
    const box = scroller.current
    if (!box || !scale) return
    const pageAt = (y: number) => {
      const next = tops.findIndex((top) => top > y)
      return Math.max(0, (next < 0 ? tops.length : next) - 1)
    }
    const first = pageAt(box.scrollTop)
    const next = {
      first,
      last: pageAt(box.scrollTop + box.clientHeight),
      current: pageAt(box.scrollTop + box.clientHeight / 3),
    }
    position.current = {
      page: first,
      share: (box.scrollTop - tops[first]!) / (sizes[first]!.height * scale),
    }
    setVisible((old) =>
      old.first === next.first && old.last === next.last && old.current === next.current
        ? old
        : next,
    )
  }, [scale, sizes, tops])

  // Runs when the layout changes and on each jump. While the pane is hidden the
  // scale is 0, so a jump waits until there is something to scroll.
  useLayoutEffect(() => {
    if (!scale) return
    if (handledJump.current !== target.jump) {
      handledJump.current = target.jump
      revealJump.current = target.text ? target.jump : -1
      position.current = { page: Math.min(target.page, sizes.length) - 1, share: 0 }
    }
    const { page, share } = position.current
    const above = share === 0 ? GAP : 0
    scroller.current!.scrollTop = tops[page]! + share * sizes[page]!.height * scale - above
    readPosition()
  }, [scale, sizes, tops, target, readPosition])

  const highlight = useCallback(
    (pageNumber: number) => {
      const box = scroller.current
      if (!box) return
      const spans = [
        ...box.querySelectorAll<HTMLElement>(
          `[data-page-number="${pageNumber}"] .textLayer [role="presentation"]`,
        ),
      ]
      for (const span of spans) span.classList.remove('cited')
      if (pageNumber !== target.page || !target.text) return
      const cited = findCitedPieces(
        spans.map((span) => span.textContent ?? ''),
        target.text,
      )
      for (const index of cited) spans[index]!.classList.add('cited')

      if (revealJump.current !== target.jump) return
      revealJump.current = -1
      const start = spans[cited[0] ?? -1]?.getBoundingClientRect()
      if (!start) return
      const view = box.getBoundingClientRect()
      const hidden = start.top < view.top || start.bottom > view.top + view.height * 0.7
      if (hidden) box.scrollTop += start.top - view.top - view.height / 4
    },
    [target],
  )

  // Pages already on screen don't draw their text again when a citation is clicked.
  useEffect(() => {
    for (let page = visible.first; page <= visible.last; page++) highlight(page + 1)
  }, [highlight, visible])

  function goTo(page: number) {
    scroller.current!.scrollTop = tops[Math.min(Math.max(page, 1), sizes.length) - 1]! - GAP
  }

  const smaller = ZOOM_STEPS.findLast((step) => step < zoom)
  const larger = ZOOM_STEPS.find((step) => step > zoom)
  const drawn = sizes
    .map((_, index) => index)
    .slice(Math.max(0, visible.first - OVERSCAN), visible.last + OVERSCAN + 1)

  return (
    <>
      <div className="pdf-tools" role="toolbar" aria-label="PDF controls">
        <form
          onSubmit={(event) => {
            event.preventDefault()
            const page = Number(pageInput)
            if (Number.isInteger(page) && page > 0) goTo(page)
            setPageInput(null)
          }}
        >
          <input
            aria-label="Page number"
            inputMode="numeric"
            disabled={!scale}
            value={pageInput ?? (sizes.length ? visible.current + 1 : '')}
            onFocus={(event) => event.target.select()}
            onChange={(event) => setPageInput(event.target.value)}
            onBlur={() => setPageInput(null)}
          />
          <span>of {sizes.length || '…'}</span>
        </form>
        <button
          type="button"
          className="icon-button"
          aria-label="Zoom out"
          disabled={!smaller || !scale}
          onClick={() => setZoom(smaller!)}
        >
          <Minus size={16} />
        </button>
        <span className="zoom">{Math.round(zoom * 100)}%</span>
        <button
          type="button"
          className="icon-button"
          aria-label="Zoom in"
          disabled={!larger || !scale}
          onClick={() => setZoom(larger!)}
        >
          <Plus size={16} />
        </button>
        <button
          type="button"
          className="icon-button"
          aria-label="Fit to width"
          title="Fit to width"
          disabled={zoom === 1}
          onClick={() => setZoom(1)}
        >
          <ChevronsLeftRight size={16} />
        </button>
      </div>
      <div
        className="pdf-scroller"
        ref={scroller}
        tabIndex={0}
        role="region"
        aria-label="PDF pages"
        onScroll={readPosition}
      >
        <Document
          file={file}
          options={OPTIONS}
          externalLinkTarget="_blank"
          externalLinkRel="noopener noreferrer nofollow"
          loading={<p className="pdf-message">Opening PDF…</p>}
          error={
            <p className="pdf-message">
              This PDF can’t be shown here. Use the button above to open it in a new tab.
            </p>
          }
          onItemClick={({ pageNumber }) => goTo(pageNumber)}
          onLoadSuccess={async (pdf) => {
            const pages = Array.from({ length: pdf.numPages }, (_, index) => index + 1)
            setSizes(
              await Promise.all(
                pages.map(async (number) => {
                  const { width, height } = (await pdf.getPage(number)).getViewport({ scale: 1 })
                  return { width, height }
                }),
              ),
            )
          }}
        >
          <div className="pdf-pages" style={{ height: totalHeight, minWidth: widest * scale }}>
            {scale > 0 &&
              drawn.map((index) => (
                <div
                  key={index}
                  className="pdf-page"
                  style={{
                    top: tops[index],
                    width: sizes[index]!.width * scale,
                    height: sizes[index]!.height * scale,
                  }}
                >
                  <Page
                    pageNumber={index + 1}
                    scale={scale}
                    devicePixelRatio={Math.min(devicePixelRatio, 2)}
                    loading={null}
                    onRenderTextLayerSuccess={() => highlight(index + 1)}
                  />
                </div>
              ))}
          </div>
        </Document>
      </div>
    </>
  )
}
