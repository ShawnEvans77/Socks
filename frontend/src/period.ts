// Reading a typed pay period. Pure functions, tested by period.test.ts.

import { fromIso, type PeriodChoice } from './api'

// The same limits as FIRST_PAY_PERIOD and LAST_PAY_PERIOD in src/constants/payroll.py.
const FIRST = 1
const LAST = 26

/** What is wrong with a typed pay period number, or '' when nothing is. The server checks it
 * again, and whether it is free: the same number comes round every year. */
export function periodProblem(typed: string): string {
  const text = typed.trim()
  if (!text) return 'Type the pay period number.'
  if (!/^\d+$/.test(text) || Number(text) < FIRST || Number(text) > LAST) {
    return `Must be from ${FIRST} to ${LAST}.`
  }
  return ''
}

/** What is typed for a number, plain: "7" for "07" or "#7". */
export const plainNumber = (text: string) => text.trim().replace(/^#?(0+(?=\d))?/, '')

/** Periods that fit what is typed so far: a number, a date in it ("12/3" or
 * "12/3/2026"), or a month. */
export function matching(text: string, choices: PeriodChoice[]) {
  const typed = plainNumber(text).toLowerCase()
  const date = /^(\d{1,2})\/(\d{0,2})(?:\/(\d{0,4}))?$/.exec(typed)
  if (!date) {
    return choices.filter(({ number, range }) => String(number).startsWith(typed) || (/[a-z]/.test(typed) && range.toLowerCase().includes(typed)))
  }
  const [, month, dayOfMonth, year = ''] = date
  // "2026" and "26", and either one half typed.
  const fitsYear = (whole: string) => whole.startsWith(year) || whole.slice(2).startsWith(year)
  return choices.filter((choice) => Array.from({ length: 14 }, (_, n) => {
    const day = fromIso(choice.start)
    day.setDate(day.getDate() + n)
    return day.getMonth() + 1 === Number(month) && (!dayOfMonth || day.getDate() === Number(dayOfMonth)) && fitsYear(String(day.getFullYear()))
  }).includes(true))
}
