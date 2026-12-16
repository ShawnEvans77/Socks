// Checking a typed pay period number. The server checks it again.

// The same limits as FIRST_PAY_PERIOD and LAST_PAY_PERIOD in src/constants/payroll.py.
const FIRST = 1
const LAST = 26

/** What is wrong with a typed pay period number, or '' when nothing is. */
export function periodProblem(typed: string, taken: string[]): string {
  const text = typed.trim()
  if (!text) return 'Type the pay period number.'
  if (!/^\d+$/.test(text) || Number(text) < FIRST || Number(text) > LAST) {
    return `Must be from ${FIRST} to ${LAST}.`
  }
  if (taken.includes(String(Number(text)))) return `Pay period ${Number(text)} already exists.`
  return ''
}
