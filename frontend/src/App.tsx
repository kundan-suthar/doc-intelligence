import { useCallback, useEffect, useState } from 'react'
import { AuthDialog } from './components/AuthDialog'
import { DeleteDialog } from './components/DeleteDialog'
import { Home } from './components/Home'
import { Sidebar } from './components/Sidebar'
import { TopBar } from './components/TopBar'
import { Workspace } from './components/Workspace'
import * as api from './lib/api'
import type { Doc, User } from './lib/types'
import { useDocuments } from './useDocuments'

const docIdFromHash = () => location.hash.match(/^#\/d\/([\w-]+)$/)?.[1] ?? null
const openDoc = (id: string | null) => {
  location.hash = id ? `#/d/${id}` : '#/'
}

export function App() {
  const [user, setUser] = useState<User | null>(null)
  const [checkingSession, setCheckingSession] = useState(api.hasToken)
  const [activeId, setActiveId] = useState(docIdFromHash)
  const [authReason, setAuthReason] = useState<string | null>(null)
  const [pendingFile, setPendingFile] = useState<File | null>(null)
  const [uploadingName, setUploadingName] = useState<string | null>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [sidebarOpen, setSidebarOpen] = useState(() => innerWidth > 900)
  const [deleting, setDeleting] = useState<Doc | null>(null)
  const { docs, error, refresh, upload, remove } = useDocuments(user?.id ?? null)

  const signOut = useCallback(() => {
    api.setToken(null)
    setUser(null)
    setPendingFile(null)
    setUploadError(null)
    setDeleting(null)
    openDoc(null)
  }, [])

  useEffect(() => {
    const onHashChange = () => setActiveId(docIdFromHash())
    addEventListener('hashchange', onHashChange)
    return () => removeEventListener('hashchange', onHashChange)
  }, [])

  useEffect(() => {
    api.setSessionExpiredHandler(() => {
      signOut()
      setAuthReason('Your session has expired. Sign in to carry on.')
    })
    if (api.hasToken())
      api
        .getMe()
        .then(setUser, (cause: Error) => setUploadError(cause.message))
        .finally(() => setCheckingSession(false))
  }, [signOut])

  // A dropped file would otherwise replace the app with the browser's viewer.
  useEffect(() => {
    const prevent = (event: DragEvent) => event.preventDefault()
    addEventListener('dragover', prevent)
    addEventListener('drop', prevent)
    return () => {
      removeEventListener('dragover', prevent)
      removeEventListener('drop', prevent)
    }
  }, [])

  const startUpload = useCallback(
    async (file: File) => {
      setUploadError(null)
      setUploadingName(file.name)
      try {
        openDoc(await upload(file))
      } catch (cause) {
        setUploadError((cause as Error).message)
      } finally {
        setUploadingName(null)
      }
    },
    [upload],
  )

  // Carry on with the file that was chosen before signing in.
  useEffect(() => {
    if (!user || !pendingFile) return
    setPendingFile(null)
    void startUpload(pendingFile)
  }, [user, pendingFile, startUpload])

  function chooseFile(file: File) {
    if (!/\.pdf$/i.test(file.name) && file.type !== 'application/pdf') {
      setUploadError(`“${file.name}” is not a PDF. Choose a PDF file.`)
      return
    }
    setUploadError(null)
    if (user) {
      void startUpload(file)
    } else {
      setPendingFile(file)
      setAuthReason(`Create an account to start chatting with “${file.name}”.`)
    }
  }

  const activeDoc = user ? docs?.find((doc) => doc.id === activeId) : undefined
  const closeSidebarOnPhone = () => innerWidth <= 900 && setSidebarOpen(false)

  let main
  if (checkingSession || (user && activeId && !docs && !error)) {
    main = <p className="centered">Loading…</p>
  } else if (user && activeDoc) {
    main = (
      <Workspace
        key={activeDoc.id}
        doc={activeDoc}
        onDelete={() => setDeleting(activeDoc)}
      />
    )
  } else {
    main = (
      <Home
        missingDoc={Boolean(user && activeId && docs)}
        uploadingName={uploadingName}
        error={uploadError}
        onFile={chooseFile}
      />
    )
  }

  return (
    <div className="app" data-sidebar={sidebarOpen ? 'open' : 'closed'}>
      <TopBar
        user={user}
        checkingSession={checkingSession}
        sidebarOpen={sidebarOpen}
        onToggleSidebar={() => setSidebarOpen((open) => !open)}
        onNew={() => openDoc(null)}
        onSignIn={() => setAuthReason('')}
        onSignOut={signOut}
      />
      {sidebarOpen && (
        <>
          <div className="scrim" onClick={() => setSidebarOpen(false)} />
          <Sidebar
            signedIn={user !== null}
            docs={docs}
            error={error}
            activeId={activeDoc?.id ?? null}
            onRetry={refresh}
            onOpen={(id) => {
              openDoc(id)
              closeSidebarOnPhone()
            }}
            onDelete={setDeleting}
            onSignIn={() => setAuthReason('')}
          />
        </>
      )}
      <main>{main}</main>
      {authReason !== null && (
        <AuthDialog
          reason={authReason}
          onSignedIn={(signedIn) => {
            setUser(signedIn)
            setAuthReason(null)
          }}
          onClose={() => {
            setAuthReason(null)
            setPendingFile(null)
          }}
        />
      )}
      {deleting && (
        <DeleteDialog
          doc={deleting}
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            await remove(deleting.id)
            if (deleting.id === activeId) openDoc(null)
          }}
        />
      )}
    </div>
  )
}
