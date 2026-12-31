import { expect, test } from 'vitest'
import { findCitedPieces } from './highlight'

const page = ['Leave Policy', 'Staff get 7 days of casual', 'leave each year.', 'Casual', '7', 'No carry-over']

test('finds text that spans several pieces, whatever the spacing', () => {
  expect(findCitedPieces(page, 'Staff get 7 days\nof casual leave  each year.')).toEqual([1, 2])
})

test('finds a table row from its stored "Header: value" form', () => {
  const row = 'Section: 2. Leave\nLeave: Casual\nDays: 7\nNotes: No carry-over\nExtra: Not specified in source'
  expect(findCitedPieces(page, row)).toEqual([3, 4, 5])
})

test('falls back to single lines when the order differs', () => {
  expect(findCitedPieces(page, 'leave each year.\nLeave Policy\nStaff get 7 days of casual')).toEqual([1, 2])
})

test('highlights nothing when the text is absent or too short', () => {
  expect(findCitedPieces(page, 'Something else entirely')).toEqual([])
  expect(findCitedPieces(page, '7')).toEqual([])
  expect(findCitedPieces([], 'Staff get 7 days of casual')).toEqual([])
})
