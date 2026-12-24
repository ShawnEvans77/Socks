// Checking an employee's details as they are typed. Pure functions, tested by details.test.ts.

export type Detail = 'first' | 'last' | 'emplid' | 'payRate' | 'department' | 'deptNumber' | 'extension'

// The most that still reads well on the PDF, the same as in src/constants/payroll.py.
const MAX_NAME = 30
const MAX_EMPLID = 20
const MAX_DEPARTMENT = 40
const MAX_DEPT_NUMBER = 15
const MAX_EXTENSION = 15
const MAX_PAY_RATE = 999

const tooLong = (text: string, most: number, unit = 'letters') =>
  [...text].length > most ? `Can't be longer than ${most} ${unit}.` : ''

const digits = (text: string, most: number, wrong: RegExp, message: string) =>
  wrong.test(text) ? message : tooLong(text, most, 'digits')

/** What is wrong with what is typed so far, or '' when nothing is. Only what typing more can't
 * fix: "885-" is fine until the form is sent. The server checks it all again. */
export function detailProblem(detail: Detail, typed: string): string {
  const text = typed.trim().replace(/\s+/g, ' ')
  switch (detail) {
    case 'first':
    case 'last':
      return tooLong(text, MAX_NAME)
    case 'department':
      return tooLong(text, MAX_DEPARTMENT)
    case 'emplid':
      return digits(text, MAX_EMPLID, /[^0-9]/, 'Use numbers only.')
    case 'deptNumber':
      return digits(text, MAX_DEPT_NUMBER, /[^0-9-]|^-|--/, 'Must be a number, such as 885-54.')
    case 'extension':
      return digits(text, MAX_EXTENSION, /[^0-9-]|^-|--/, 'Must be a number, such as 5821.')
    case 'payRate':
      if (!/^\$? ?[0-9]*(\.[0-9]{0,2})?$/.test(text)) return 'Must be a dollar amount, such as 19.12.'
      return Number(text.replace(/^\$ ?/, '')) > MAX_PAY_RATE ? `Can't be more than $${MAX_PAY_RATE} an hour.` : ''
  }
}
