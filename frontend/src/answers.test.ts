import { beforeEach, expect, test, vi } from 'vitest'
import { clearDrafts, hoursOf, loadDraft, lookOf, saveDraft, type Answer } from './answers'
import type { Day, Sheet } from './api'
import { sameHours } from './days'
import { NO_TIMES } from './time'

const answer = (kind: Answer['kind'], more: Partial<Answer> = {}): Answer => ({ picked: true, kind, skipped: [], times: NO_TIMES, ...more })
const day = (rest: Day['rest'], ...minutes: number[]): Day => ({
  name: 'Monday, Dec 14', date: '2026-12-14', rest, times: NO_TIMES,
  shifts: minutes.map((each, n) => ({ text: `shift ${n}`, minutes: each })),
})
const split = day('worked', 180, 60)
const off = day('off')
const sheet = (...days: Day[]) => ({ employee: { name: 'Ada Test' }, days }) as Sheet

const kept = new Map<string, string>()
beforeEach(() => {
  kept.clear()
  vi.stubGlobal('sessionStorage', {
    getItem: (key: string) => kept.get(key) ?? null,
    setItem: (key: string, value: string) => kept.set(key, value),
    removeItem: (key: string) => kept.delete(key),
    key: (n: number) => [...kept.keys()][n] ?? null,
    get length() { return kept.size },
  })
})

test('counts the hours of a day from what was said about it', () => {
  expect(hoursOf(split)).toBe(4)
  expect(hoursOf(split, answer('open'))).toBe(4)
  expect(hoursOf(split, answer('missed', { picked: false }))).toBe(4)
  expect(hoursOf(split, answer('missed'))).toBe(0)
  expect(hoursOf(split, answer('part', { skipped: [0] }))).toBe(1)
  expect(hoursOf(split, answer('part', { skipped: [0, 1] }))).toBe(0)
  expect(hoursOf(split, answer('custom', { times: ['9', '11:30', '', ''] }))).toBe(2.5)
  expect(hoursOf(off, answer('custom'))).toBe(0)
  expect(hoursOf(off)).toBe(0)
})

test('rounds a day once, not each of its shifts', () => {
  expect(hoursOf(day('worked', 50, 50))).toBe(1.67)
})

test('names each kind of day', () => {
  expect([split, off, day('closed')].map((each) => lookOf(each))).toEqual([['worked', 'Worked'], ['off', 'Off'], ['closed', 'Closed']])
  expect(lookOf(split, answer('open'))).toEqual(['open', 'What happened?'])
  expect(lookOf(split, answer('missed'))).toEqual(['missed', 'Missed'])
  expect(lookOf(split, answer('part', { skipped: [1] }))).toEqual(['extra', 'Part missed'])
  expect(lookOf(split, answer('part', { skipped: [0, 1] }))).toEqual(['missed', 'Missed'])
  expect(lookOf(split, answer('custom'))).toEqual(['extra', 'Different'])
  expect(lookOf(off, answer('custom'))).toEqual(['extra', 'Extra'])
  expect(lookOf(split, answer('missed', { picked: false }))).toEqual(['worked', 'Worked'])
})

test('a draft comes back until it is cleared', () => {
  const draft = { emplid: '12345678', answers: { 0: answer('missed'), 1: answer('custom', { times: ['9', '5', '', ''] }) } }
  saveDraft('Ada Test', '2026-12-13', draft)
  expect(loadDraft(sheet(split, off), '2026-12-13')).toEqual(draft)
  // Another pay period keeps only the EMPLID.
  expect(loadDraft(sheet(split, off), '2026-12-27')).toEqual({ emplid: '12345678', answers: {} })
  saveDraft('Ada Test', '2026-12-27', draft)
  saveDraft('Ada Testa', '2026-12-13', draft)
  clearDrafts('Ada Test')
  // Every pay period of theirs, since a new start can go on to any of them.
  for (const start of ['2026-12-13', '2026-12-27']) {
    expect(loadDraft(sheet(split, off), start)).toEqual({ emplid: '', answers: {} })
  }
  expect([...kept.keys()]).toEqual(['socks Ada Testa, 2026-12-13', 'socks Ada Testa, EMPLID'])
})

test('reads a draft saved by an earlier version', () => {
  kept.set('socks Ada Test, 2026-12-13', '{"0":{"picked":true,"kind":"part","skipped":[1],"times":["","","",""]}}')
  kept.set('socks Ada Test, EMPLID', '12345678')
  expect(loadDraft(sheet(split), '2026-12-13')).toEqual({ emplid: '12345678', answers: { 0: answer('part', { skipped: [1] }) } })
})

test('drops answers the schedule no longer fits, and drafts it cannot read', () => {
  saveDraft('Ada Test', '2026-12-13', { emplid: '', answers: { 0: answer('part', { skipped: [1] }), 1: answer('missed'), 2: answer('custom') } })
  expect(loadDraft(sheet(day('worked', 60), off, off), '2026-12-13').answers).toEqual({ 2: answer('custom') })
  kept.set('socks Ada Test, 2026-12-13', 'not json')
  expect(loadDraft(sheet(split), '2026-12-13').answers).toEqual({})
})

test('empty days copy the last one typed in that is ready', () => {
  const rows = [
    { n: 0, times: ['9', '5', '', ''] }, { n: 1, times: NO_TIMES },
    { n: 2, times: ['10', '4', '', ''] }, { n: 3, times: ['10', '', '', ''] },
  ] as { n: number; times: Answer['times'] }[]
  expect(sameHours(rows, null)).toMatchObject({ source: { n: 0 }, blank: [{ n: 1 }], ready: [{ n: 0 }, { n: 2 }] })
  expect(sameHours(rows, 2).source?.n).toBe(2)
  // Half typed, so there is nothing to copy from it yet.
  expect(sameHours(rows, 3).source?.n).toBe(0)
  expect(sameHours([], 0).source).toBeUndefined()
})
