import { expect, test } from 'vitest'
import { readDay, readTime, type Times } from './time'

const day = (...texts: string[]) => readDay([...texts, '', '', '', ''].slice(0, 4) as Times)

const reads = (title: string, table: string[][]) => test(title, () => {
  for (const [start, end, shownStart, shownEnd] of table as [string, string, string, string][]) {
    const { shown, problem } = day(start, end)
    expect(problem, `${start} to ${end}`).toBeNull()
    expect(shown.slice(0, 2), `${start} to ${end}`).toEqual([shownStart, shownEnd])
  }
})

reads('guesses AM and PM from working hours', [
  ['9', '5', '9 AM', '5 PM'],
  ['1', '4', '1 PM', '4 PM'],
  ['12', '3', '12 PM', '3 PM'],
  ['7', '11', '7 AM', '11 AM'],
  ['8', '12', '8 AM', '12 PM'],
  ['11', '12', '11 AM', '12 PM'],
  ['10', '7', '10 AM', '7 PM'],
  ['5', '845', '5 PM', '8:45 PM'],
  ['6', '9', '6 PM', '9 PM'],
  ['8', '8', '8 AM', '8 PM'],
  ['9', '930', '9 AM', '9:30 AM'],
  ['12', '1230', '12 PM', '12:30 PM'],
])

reads('reads a time in any common shape', [
  ['9a', '5p', '9 AM', '5 PM'],
  ['9am', '215p', '9 AM', '2:15 PM'],
  ['9 A.M.', '5 P.M.', '9 AM', '5 PM'],
  ['930', '12:30', '9:30 AM', '12:30 PM'],
  ['9.30', 'noon', '9:30 AM', '12 PM'],
  ['09:00', '14:00', '9 AM', '2 PM'],
  ['0930', '1430', '9:30 AM', '2:30 PM'],
  [' 9 am ', '2:15pm', '9 AM', '2:15 PM'],
  ['9 AM', '2:15 PM', '9 AM', '2:15 PM'],
])

reads('a typed AM or PM always wins, and helps the other time', [
  ['5am', '7', '5 AM', '7 AM'],
  ['7pm', '9', '7 PM', '9 PM'],
  ['6', '2pm', '6 AM', '2 PM'],
  ['9', '11pm', '9 AM', '11 PM'],
])

test("refuses what isn't a time", () => {
  for (const text of ['soon', '25', '9:60', '13pm', '0', '9:5', '12345', '', '9-5']) {
    expect(readTime(text), text).toBeNull()
  }
})

test('says each problem and points to its field', () => {
  for (const [texts, message, at, empty] of [
    [[], 'Type a start time.', 0, true],
    [['9'], 'Type an end time.', 1, true],
    [['', '5'], 'Type a start time.', 0, true],
    [['soon', '5'], "That isn't a time. Try 9 AM or 2:15 PM.", 0, false],
    [['9', 'later'], "That isn't a time. Try 9 AM or 2:15 PM.", 1, false],
    [['5pm', '9am'], 'The end is before the start.', 1, false],
    [['5pm', '5pm'], 'The start and end are the same.', 1, false],
    [['9', '12', '1'], 'Type an end time.', 3, true],
    [['9', '12', '11', '2'], 'The two shifts overlap.', 2, false],
    [['9', '12', '12', '2'], 'The two shifts touch. Type them as one.', 2, false],
  ] as [string[], string, number, boolean][]) {
    expect(day(...texts).problem, texts.join(' ')).toEqual({ text: message, at, empty })
  }
})

test('says the hours back', () => {
  expect(day('9', '5').said).toBe('9 AM to 5 PM, 8 hours')
  expect(day('9', '10').said).toBe('9 AM to 10 AM, 1 hour')
  expect(day('9', '1230', '130', '5').said).toBe('9 AM to 12:30 PM, 1:30 PM to 5 PM, 7 hours')
  // The later shift can be typed first.
  expect(day('1', '5', '9', '12').said).toBe('9 AM to 12 PM, 1 PM to 5 PM, 7 hours')
  expect(day('9', '9:20').hours).toBe(0.33)
})

test('waits for a start before guessing an end', () => {
  expect(day('', '5').shown).toEqual(['', '5', '', ''])
  expect(day('9', '').shown).toEqual(['9 AM', '', '', ''])
})
