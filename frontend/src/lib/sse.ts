import type { ChatEvent } from './types'

/** Yield the JSON payload of each server-sent event in a response body. */
export async function* readEvents(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<ChatEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true })
      const blocks = buffer.split(/\r?\n\r?\n/)
      // The last block is incomplete until the stream ends.
      buffer = done ? '' : (blocks.pop() ?? '')
      for (const block of blocks) {
        const data = block
          .split(/\r?\n/)
          .filter((line) => line.startsWith('data:'))
          .map((line) => line.slice(5).trimStart())
          .join('\n')
        if (data) yield JSON.parse(data) as ChatEvent
      }
      if (done) return
    }
  } finally {
    await reader.cancel().catch(() => {})
  }
}
