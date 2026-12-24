import { expect, test } from 'vitest'
import { detailProblem, type Detail } from './details'

const fine = (detail: Detail, ...typed: string[]) => {
  for (const text of typed) expect(detailProblem(detail, text), `${detail}: ${text}`).toBe('')
}
const wrong = (detail: Detail, message: string, ...typed: string[]) => {
  for (const text of typed) expect(detailProblem(detail, text), `${detail}: ${text}`).toBe(message)
}

test('names and departments have room for real ones, and no more than fits', () => {
  for (const which of ['first', 'last'] as const) {
    fine(which, '', 'Ada', "O'Brien-Smith", 'Maria de los Angeles Guadalupe', 'x'.repeat(30), `  ${'x'.repeat(30)}  `, '王小明', '𠮷'.repeat(30))
    wrong(which, "Can't be longer than 30 letters.", 'x'.repeat(31), 'sweferferfklergmerlkgmerlgkrmtgkltrmglkrtgmrt')
  }
  fine('department', 'Learning Center', 'x'.repeat(40))
  wrong('department', "Can't be longer than 40 letters.", 'x'.repeat(41))
})

test('an EMPLID is only digits, of any length that fits', () => {
  fine('emplid', '', '1', '12345678', ' 12345678 ', '1'.repeat(20))
  wrong('emplid', 'Use numbers only.', '4e44refvroigjrtigojtrgoigjtoigjrtiogj', '1234-5678', '12 34', '１２')
  wrong('emplid', "Can't be longer than 20 digits.", '1'.repeat(21))
})

test('numbers with dashes can be half typed', () => {
  fine('deptNumber', '', '885', '885-', '885-54', '1'.repeat(15))
  wrong('deptNumber', 'Must be a number, such as 885-54.', 'abc', '-5', '885--54', '885 54')
  wrong('deptNumber', "Can't be longer than 15 digits.", '1'.repeat(16))
  fine('extension', '', '5821', '0042')
  wrong('extension', 'Must be a number, such as 5821.', 'x5821')
  wrong('extension', "Can't be longer than 15 digits.", '1'.repeat(16))
})

test('pay can be half typed too', () => {
  fine('payRate', '', '$', '0', '19', '19.', '19.1', '19.12', '.5', '$19.12', '999')
  wrong('payRate', 'Must be a dollar amount, such as 19.12.', 'twenty', '19.123', '9,50', '-5', '1e2')
  wrong('payRate', "Can't be more than $999 an hour.", '1000', '999.01')
})
