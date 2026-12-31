export interface Route {
  docId: string | null
  /** A chat's id, 'new' for an empty one, or null for the document's latest. */
  chat: string | null
}

export function parseRoute(hash: string): Route {
  const [, docId = null, chat = null] =
    hash.match(/^#\/d\/([\w-]+)(?:\/chat\/([\w-]+))?$/) ?? []
  return { docId, chat }
}

export const routeHash = ({ docId, chat }: Route) =>
  docId ? `#/d/${docId}${chat ? `/chat/${chat}` : ''}` : '#/'
