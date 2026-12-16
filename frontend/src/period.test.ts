import { expect, test } from 'vitest'
import { periodProblem } from './period'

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
