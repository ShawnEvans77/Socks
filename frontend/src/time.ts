// Reading the times people type. Pure functions, tested by time.test.ts. The
// server checks every time again before it reaches a timesheet.

/** One day's four fields: start and end, then start and end of a second shift. */
export type Times = [string, string, string, string]

export const NO_TIMES: Times = ['', '', '', '']
/** What each of the four fields is called in a message. */
export const FIELD_NAMES = ['Start time', 'End time', 'Second shift start time', 'Second shift end time']
const quoted = (text: string) => `“${text.length > 12 ? `${text.slice(0, 11)}…` : text}”`
const notATime = (at: number, text: string) =>
  `${FIELD_NAMES[at]} ${quoted(text)} isn't a time. Times are written like 2 PM or 9:30 AM.`
const NOON = 12 * 60

interface ReadTime {
  hour: number
  /** Minutes after midnight. When AM or PM has to be guessed, the morning reading. */
  minutes: number
  sure: boolean
}

/** Reads "9", "930", "2:15p", "14:00" or "noon". */
export function readTime(text: string): ReadTime | null {
  const typed = text.trim().toLowerCase().replace(/\s+/g, ' ')
  if (typed === 'noon') return { hour: 12, minutes: NOON, sure: true }
  const match = /^(\d{1,2})(?:[:.]?([0-5]\d))? ?(?:([ap])\.?(?:m\.?)?)?$/.exec(typed)
  if (!match) return null
  const [, hourText = '', pastText, half] = match
  const hour = Number(hourText)
  const past = Number(pastText ?? 0)
  if (hour > 23 || (hour === 0 && !pastText) || (half && (hour === 0 || hour > 12))) return null
  const morning = (hour % 12) * 60 + past
  if (half) return { hour, minutes: morning + (half === 'p' ? NOON : 0), sure: true }
  // 14:00 and 09:00 are clock times with nothing to guess.
  if (hour === 0 || hour > 12 || (hourText[0] === '0' && pastText)) {
    return { hour, minutes: hour * 60 + past, sure: true }
  }
  return { hour, minutes: morning, sure: false }
}

/** A start from 7 to 11 is in the morning. The end is the first match after it. */
export function readShift(startText: string, endText: string): [number | null, number | null] {
  const start = readTime(startText)
  const end = readTime(endText)
  let from = start && start.minutes
  let to = end && end.minutes
  if (start && from !== null && !start.sure) {
    const afternoon = start.hour < 7 || start.hour === 12
    // "6" to "2 PM" only works as a morning start.
    const mustBeMorning = end?.sure && end.minutes > from && end.minutes < from + NOON
    if (afternoon && !mustBeMorning) from += NOON
  }
  if (end && to !== null && !end.sure) {
    if (from === null) to = null
    else if (to <= from) to += NOON
  }
  return [from, to]
}

function formatTime(minutes: number): string {
  const hour = Math.floor(minutes / 60)
  const past = minutes % 60
  return `${hour % 12 || 12}${past ? `:${String(past).padStart(2, '0')}` : ''} ${hour < 12 ? 'AM' : 'PM'}`
}

/** Hours are rounded for each day, the way the PDF does it. */
export const toHours = (minutes: number) => Math.round(minutes / 0.6) / 100
export const addHours = (hours: number[]) => Math.round(hours.reduce((sum, n) => sum + n, 0) * 100) / 100
export const sayHours = (hours: number) => `${hours} ${hours === 1 ? 'hour' : 'hours'}`

interface Problem {
  text: string
  /** Which of the four fields it is about. */
  at: number
  /** The field is only empty so far, which is no mistake until the form is sent. */
  empty: boolean
}

export interface ReadDay {
  /** What to show in each field: "9" as "9 AM" once it is understood. */
  shown: Times
  hours: number
  /** The first problem, the one the message is about. */
  problem: Problem | null
  /** Every problem, so each wrong field can be marked. */
  problems: Problem[]
}

export function readDay(texts: Times): ReadDay {
  const shown: Times = [...texts]
  const shifts: [number, number][] = []
  const problems: Problem[] = []
  const fail = (text: string, at: number, empty = false) => problems.push({ text, at, empty })

  for (const at of [0, 2] as const) {
    const startText = texts[at].trim()
    const endText = texts[at === 0 ? 1 : 3].trim()
    if (at === 2 && !startText && !endText) continue
    const [start, end] = readShift(startText, endText)
    if (start !== null) shown[at] = formatTime(start)
    if (end !== null) shown[at === 0 ? 1 : 3] = formatTime(end)
    if (startText && start === null) fail(notATime(at, startText), at)
    if (endText && !readTime(endText)) fail(notATime(at + 1, endText), at + 1)
    if (!startText) fail('Type a start time.', at, true)
    if (!endText) fail('Type an end time.', at + 1, true)
    if (start === null || end === null) continue
    const endName = FIELD_NAMES[at + 1]
    if (end === start) fail(`${endName} ${formatTime(end)} is the same as the start time.`, at + 1)
    if (end < start) fail(`${endName} ${formatTime(end)} is before the start time ${formatTime(start)}.`, at + 1)
    shifts.push([start, end])
  }

  shifts.sort((a, b) => a[0] - b[0])
  const [first, second] = shifts
  if (!problems.length && first && second) {
    const starts = formatTime(second[0])
    const ends = formatTime(first[1])
    if (second[0] < first[1]) fail(`The second shift starts at ${starts}, before the first one ends at ${ends}.`, 2)
    if (second[0] === first[1]) fail(`The second shift starts right when the first one ends at ${ends}. Make them one shift.`, 2)
  }
  const problem = problems[0] ?? null
  const hours = problem ? 0 : toHours(shifts.reduce((sum, [start, end]) => sum + end - start, 0))
  return { shown, hours, problem, problems }
}
