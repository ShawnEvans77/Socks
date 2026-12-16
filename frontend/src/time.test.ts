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
    [['soon', '5'], "Start time “soon” isn't a time. Times are written like 2 PM or 9:30 AM.", 0, false],
    [['9', 'later'], "End time “later” isn't a time. Times are written like 2 PM or 9:30 AM.", 1, false],
    [['9', '12', '1', 'eoigej'], "Second shift end time “eoigej” isn't a time. Times are written like 2 PM or 9:30 AM.", 3, false],
    [['9', 'a very long mistake'], "End time “a very long…” isn't a time. Times are written like 2 PM or 9:30 AM.", 1, false],
    [['5pm', '9am'], 'End time 9 AM is before the start time 5 PM.', 1, false],
    [['5pm', '5pm'], 'End time 5 PM is the same as the start time.', 1, false],
    [['9', '12', '1'], 'Type an end time.', 3, true],
    [['9', '12', '11', '2'], 'The second shift starts at 11 AM, before the first one ends at 12 PM.', 2, false],
    [['9', '12', '12', '2'], 'The second shift starts right when the first one ends at 12 PM. Make them one shift.', 2, false],
  ] as [string[], string, number, boolean][]) {
    expect(day(...texts).problem, texts.join(' ')).toEqual({ text: message, at, empty })
  }
})

test('finds every wrong field, not just the first', () => {
  expect(day('1pmmm', '2 PMmm').problems.map((problem) => problem.at)).toEqual([0, 1])
  expect(day('9', '5', 'x', 'y').problems.map((problem) => problem.at)).toEqual([2, 3])
})

test('counts the hours', () => {
  expect(day('9', '5').hours).toBe(8)
  expect(day('9', '1230', '130', '5').hours).toBe(7)
  // The later shift can be typed first.
  expect(day('1', '5', '9', '12').hours).toBe(7)
  expect(day('9', '9:20').hours).toBe(0.33)
  expect(day('9', 'later').hours).toBe(0)
})

test('waits for a start before guessing an end', () => {
  expect(day('', '5').shown).toEqual(['', '5', '', ''])
  expect(day('9', '').shown).toEqual(['9 AM', '', '', ''])
})
