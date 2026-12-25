import { expect, test } from 'vitest'
import type { PeriodChoice } from './api'
import { matching, periodProblem } from './period'

test('takes only 1 to 26', () => {
  for (const typed of ['0', '27', '99', '-1', '1.5', '1e2', 'five']) {
    expect(periodProblem(typed), typed).toBe('Must be from 1 to 26.')
  }
  for (const typed of ['1', '26', ' 7 ', '07']) expect(periodProblem(typed), typed).toBe('')
})

test('asks for a number', () => {
  expect(periodProblem('')).toBe('Type the pay period number.')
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
  expect(found('026')).toEqual([26])
  expect(found('05/31')).toEqual([12])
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

test('finds periods by a date with its year, also half typed', () => {
  const years = [...choices, { number: 26, start: '2025-12-14', range: 'Dec 14, 2025 to Dec 27, 2025' }] as PeriodChoice[]
  const starts = (text: string) => matching(text, years).map(({ start }) => start)
  for (const typed of ['12/20/2026', '12/20/26']) expect(starts(typed), typed).toEqual(['2026-12-13'])
  for (const typed of ['12/20', '12/20/', '12/20/2', '12/20/20']) expect(starts(typed), typed).toEqual(['2026-12-13', '2025-12-14'])
  // A period that runs into the next year has dates in both.
  expect(starts('1/9/2027')).toEqual(['2026-12-27'])
  expect(starts('1/9/2026')).toEqual([])
})

test('finds periods by month', () => {
  expect(found('dec')).toEqual([1, 26])
  expect(found('JUN')).toEqual([12])
  expect(found('dec 13')).toEqual([26])
  expect(found('march')).toEqual([])
})
