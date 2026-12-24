// What someone says about the days of their timesheet. Tested by answers.test.ts.

import type { Day, Sheet } from './api'
import type { Look } from './days'
import { readDay, toHours, type Times } from './time'

/** What someone said about one day. "open" means picked, but not answered yet. */
export interface Answer {
  picked: boolean
  kind: 'open' | 'missed' | 'part' | 'custom'
  skipped: number[]
  times: Times
}

export interface Draft {
  emplid: string
  answers: Record<number, Answer>
}

// Answers survive a refresh, Back and "Change something", until a new start.

/** One draft for each person and the start of the pay period. */
const draftKey = (name: string, start: string) => `socks ${name}, ${start}`

// Kept apart from the answers, so changing the pay period doesn't ask for it again.
const emplidKey = (name: string) => `socks ${name}, EMPLID`

/** Forget everything said for this person, whichever pay period it was about. */
export function clearDrafts(name: string) {
  const keys = Array.from({ length: sessionStorage.length }, (_, n) => sessionStorage.key(n)!)
  for (const key of keys) {
    if (key.startsWith(draftKey(name, ''))) sessionStorage.removeItem(key)
  }
}

export function saveDraft(name: string, start: string, draft: Draft) {
  sessionStorage.setItem(draftKey(name, start), JSON.stringify(draft.answers))
  sessionStorage.setItem(emplidKey(name), draft.emplid)
}

export function loadDraft(sheet: Sheet, start: string): Draft {
  const draft: Draft = { emplid: sessionStorage.getItem(emplidKey(sheet.employee.name)) ?? '', answers: {} }
  try {
    const saved = JSON.parse(sessionStorage.getItem(draftKey(sheet.employee.name, start)) ?? 'null') as Draft['answers'] | null
    if (!saved) return draft
    for (const [n, answer] of Object.entries(saved)) {
      // The schedule can have changed since. Keep only answers that still fit.
      const day = sheet.days[Number(n)]!
      const fits = day.rest === 'worked'
        ? answer.kind !== 'part' || answer.skipped.every((shift) => shift < day.shifts.length)
        : answer.kind === 'custom'
      if (fits) draft.answers[Number(n)] = answer
    }
  } catch { /* unreadable: start clean */ }
  return draft
}

/** How long someone worked that day, counting what they said about it. */
export function hoursOf(day: Day, answer?: Answer) {
  const kind = answer?.picked ? answer.kind : 'open'
  if (kind === 'missed') return 0
  if (kind === 'custom') return readDay(answer!.times).hours
  return toHours(day.shifts.reduce((sum, shift, n) => sum + (kind === 'part' && answer!.skipped.includes(n) ? 0 : shift.minutes), 0))
}

/** How a day's button looks, and what it says when read out. */
export function lookOf(day: Day, answer?: Answer): [Look, string] {
  if (!answer?.picked) return [day.rest, { worked: 'Worked', off: 'Off', closed: 'Closed' }[day.rest]]
  if (answer.kind === 'open') return ['open', 'What happened?']
  if (answer.kind === 'missed') return ['missed', 'Missed']
  if (answer.kind === 'part') return answer.skipped.length === day.shifts.length ? ['missed', 'Missed'] : ['extra', 'Part missed']
  return ['extra', day.rest === 'worked' ? 'Different' : 'Extra']
}
