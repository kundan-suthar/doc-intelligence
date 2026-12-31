import { beforeAll, expect, test, vi } from 'vitest'
import { linkCitations } from './citations'
import { readEvents } from './sse'

beforeAll(() => {
  vi.stubGlobal('localStorage', { getItem: () => null, setItem() {}, removeItem() {} })
})

function streamOf(bytes: Uint8Array, size: number) {
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (let i = 0; i < bytes.length; i += size) controller.enqueue(bytes.slice(i, i + size))
      controller.close()
    },
  })
}

test.each([1, 7, 1000])('events survive being split every %i bytes', async (size) => {
  const text =
    'event: token\ndata: {"type":"token","delta":"héllo \\n\\n ✓"}\n\n' +
    'event: message_complete\ndata: {"type":"message_complete","finish_reason":"stop"}\n\n'
  const events = []
  for await (const event of readEvents(streamOf(new TextEncoder().encode(text), size)))
    events.push(event)

  expect(events).toEqual([
    { type: 'token', delta: 'héllo \n\n ✓' },
    { type: 'message_complete', finish_reason: 'stop' },
  ])
})

test('citation markers become links and other brackets are left alone', () => {
  expect(linkCitations('Ten days [S1][S12]. See [note] and [S].')).toBe(
    'Ten days. [S1](#cite-S1)[S12](#cite-S12) See [note] and [S].',
  )
  expect(linkCitations('Casual [S1] and earned leave')).toBe(
    'Casual [S1](#cite-S1) and earned leave',
  )
})

test('saved messages keep usable citations and mark unfinished answers', async () => {
  const { toChatMessage } = await import('./api')
  const saved = { id: '1', role: 'assistant', content: 'Seven [S2]' } as const
  const citations = [
    { source_id: 'S2', page_number: 4, text: 'Seven days' },
    { source_id: null, page_number: 9, text: '' },
  ]

  expect(toChatMessage({ ...saved, status: 'completed', citations })).toMatchObject({
    text: 'Seven [S2]',
    state: 'done',
    citations: [{ sourceId: 'S2', page: 4, text: 'Seven days' }],
  })
  expect(toChatMessage({ ...saved, status: 'failed', citations: [] }).state).toBe('stopped')
})

test('server errors are turned into readable messages', async () => {
  const { errorMessage } = await import('./api')
  expect(errorMessage(409, { detail: 'Already exists' })).toBe('Already exists')
  expect(errorMessage(422, { detail: [{ msg: 'Too short' }] })).toBe('Too short')
  expect(errorMessage(500, null)).toContain('Something went wrong')
})
