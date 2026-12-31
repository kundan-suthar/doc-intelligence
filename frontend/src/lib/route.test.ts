import { expect, test } from 'vitest'
import { parseRoute, routeHash } from './route'

test.each([
  { docId: null, chat: null },
  { docId: 'a-1', chat: null },
  { docId: 'a-1', chat: 'new' },
  { docId: 'a-1', chat: 'b-2' },
])('reads back the address of %o', (route) => {
  expect(parseRoute(routeHash(route))).toEqual(route)
})

test('opens the home page for an unknown address', () => {
  expect(parseRoute('#/other')).toEqual({ docId: null, chat: null })
})
