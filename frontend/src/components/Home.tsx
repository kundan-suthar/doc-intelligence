import { LoaderCircle, Upload } from 'lucide-react'
import { useRef, useState } from 'react'

interface Props {
  missingDoc: boolean
  uploadingName: string | null
  error: string | null
  onFile: (file: File) => void
}

export function Home({ missingDoc, uploadingName, error, onFile }: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)

  return (
    <div className="home">
      <h1>
        Ask your PDF.
        <br />
        <em>See the page it came from.</em>
      </h1>
      {missingDoc && (
        <p className="error" role="alert">
          That PDF isn’t in your account. It may have been deleted.
        </p>
      )}
      <div className="card">
        <div
          className="dropzone"
          data-dragging={dragging || undefined}
          onDragOver={(event) => {
            event.preventDefault()
            setDragging(true)
          }}
          onDragLeave={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget as Node | null))
              setDragging(false)
          }}
          onDrop={(event) => {
            event.preventDefault()
            setDragging(false)
            const file = event.dataTransfer.files[0]
            if (file && !uploadingName) onFile(file)
          }}
        >
          {uploadingName ? (
            <p role="status">
              <LoaderCircle size={18} className="spin" /> Uploading {uploadingName}…
            </p>
          ) : (
            <>
              <span>Drop a PDF here or</span>
              <button type="button" className="button" onClick={() => input.current!.click()}>
                Choose a file <Upload size={16} />
              </button>
            </>
          )}
          <input
            ref={input}
            type="file"
            accept="application/pdf,.pdf"
            hidden
            onChange={(event) => {
              const file = event.target.files?.[0]
              event.target.value = ''
              if (file) onFile(file)
            }}
          />
        </div>
        <figure className="example">
          <figcaption>Example</figcaption>
          <p className="bubble">How many days of casual leave do I get?</p>
          <p>
            You get 7 days of casual leave a year. Unused days don’t carry over.{' '}
            <span className="cite">p. 4</span>
          </p>
        </figure>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  )
}
