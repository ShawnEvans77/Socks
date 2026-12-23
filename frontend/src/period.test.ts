import { expect, test } from 'vitest'
import type { PeriodChoice } from './api'
import { matching, periodProblem } from './period'

test('takes only 1 to 26', () => {
  for (const typed of ['0', '27', '99', '-1', '1.5', '1e2', 'five']) {
    expect(periodProblem(typed, []), typed).toBe('Must be from 1 to 26.')
  }
  for (const typed of ['1', '26', ' 7 ', '07']) expect(periodProblem(typed, []), typed).toBe('')
})

test('asks for a number and refuses one already in the list', () => {
  expect(periodProblem('', [])).toBe('Type the pay period number.')
  expect(periodProblem('5', ['5'])).toBe('Pay period 5 already exists.')
  expect(periodProblem('05', ['5'])).toBe('Pay period 5 already exists.')
})

const choices = [
  { number: 1, start: '2026-12-27', range: 'Dec 27, 2026 to Jan 9, 2027' },
  { number: 12, start: '2026-05-31', range: 'May 31, 2026 to Jun 13, 2026' },
  { number: 26, start: '2026-12-13', range: 'Dec 13, 2026 to Dec 26, 2026' },
] as PeriodChoice[]
const found = (text: string) => matching(text, choices).map(({ number }) => number)

test('finds periods by the start of their number', () => {
  expect(found('1')).toEqual([1, 12])
  expect(found(' #26 ')).toEqual([26])
  expect(found('6')).toEqual([])
  // Digits never match the dates, only the number.
  expect(found('2026')).toEqual([])
  expect(found('')).toEqual([1, 12, 26])
})

test('finds periods by a date in them, or the start of one', () => {
  expect(found('12/26')).toEqual([26])
  expect(found('12/27')).toEqual([1])
  expect(found('1/9')).toEqual([1])
  expect(found('1/10')).toEqual([])
  expect(found('12/')).toEqual([1, 26])
})

test('finds periods by month', () => {
  expect(found('dec')).toEqual([1, 26])
  expect(found('JUN')).toEqual([12])
  expect(found('dec 13')).toEqual([26])
  expect(found('march')).toEqual([])
})
