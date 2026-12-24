import { useCallback, useEffect, useState } from 'react'
import type { Times } from './time'

// What Flask sends (see web/app.py).

export interface Employee {
  name: string
  first: string
  last: string
  emplid: string
  payRate: string
  department: string
  deptNumber: string
  extension: string
  hours: number
  /** Sunday first. */
  schedule: Times[]
}

export interface Period {
  number: number
  /** Also what tells periods apart, since the numbers come round again every year. */
  start: string
  range: string
  due: string
  daysLeft: number | null
}

export interface Saved {
  file: string
  version: number
  /** Empty when more than one person could have this file name. */
  owner: string
  /** Empty, and number and start null, when the pay period isn't certain. */
  range: string
  number: number | null
  start: string | null
}

export interface Timesheets {
  timesheets: Saved[]
}

export interface Home {
  employees: Employee[]
  period: Period | null
  /** The start of the pay period that has today in it. */
  current: string | null
  hasPeriods: boolean
  stillDue: Period | null
}

export interface Day {
  name: string
  date: string
  rest: 'worked' | 'off' | 'closed'
  shifts: { text: string; minutes: number }[]
  times: Times
}

export type PeriodChoice = Period & { now: boolean }

export interface Sheet {
  employee: Employee
  period: Period | null
  /** Every pay period, newest first. */
  choices: PeriodChoice[]
  days: Day[]
}

/** One thing drawn on the form, in PDF points from the bottom left of the page. */
export type Mark =
  | { kind: 'text'; x: number; y: number; text: string; size: number; bold: boolean; anchor: 'start' | 'middle' | 'end' }
  | { kind: 'line'; x1: number; y1: number; x2: number; y2: number; width: number }
  | { kind: 'clear'; x: number; y: number; width: number; height: number }

export interface Made {
  employee: string
  period: Period
  total: number
  weeks: number[]
  payday: string
  file: string
  version: number
  marks: Mark[]
}

export interface Employees {
  employees: Employee[]
  defaults: Pick<Employee, 'payRate' | 'department' | 'deptNumber' | 'extension'>
}

export interface PeriodDates {
  start: string
  due: string
  pay: string
}

export interface PeriodRow {
  number: string
  end: string
  isCurrent: boolean
  values: PeriodDates
}

export interface PayPeriods {
  rows: PeriodRow[]
  years: string[]
  missing: number
  next: PeriodDates & { number: string }
}

export interface DaysOff {
  dates: string[]
  /** Days off that come with Socks and aren't in the list. */
  missing: string[]
}

/** latest is set only when a newer Socks is out (and GitHub could be reached). */
export interface Update {
  current: string
  /** Set only when this copy can update to a newer Socks. */
  latest: string | null
  page: string | null
  /** Whether it can put the update in by itself. An unzipped copy can't. */
  installs: boolean
  /** The latest release GitHub named, newer or not, and what's new in it. */
  released: string | null
  notes: string[]
  /** Whether GitHub answered. */
  reached: boolean
}

/** How the PDF prints the pay period, and this period both ways. */
export interface Settings {
  periodDates: boolean
  samples: { dates: string; number: string }
}

/** Anything a refused request can say. Keys in dayErrors are day numbers. */
export interface Refusal {
  error?: string
  field?: string
  fixSchedule?: boolean
  emplidError?: string
  errors?: Record<string, string>
  dayErrors?: Record<string, string>
}

export class ApiError extends Error {
  constructor(readonly status: number, readonly body: Refusal) {
    super(body.error ?? 'Something went wrong.')
  }
}

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, init)
  } catch {
    throw new ApiError(0, { error: "Can't reach Socks. Check that it's still running, then try again." })
  }
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new ApiError(response.status, body)
  return body as T
}

export const post = <T = { message: string }>(url: string, body: object) =>
  call<T>(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

/** Load a page's data. The old data stays while a reload is on its way. */
export function useData<T>(url: string) {
  const [state, setState] = useState<{ url: string; data?: T; error?: ApiError }>({ url })
  const [turn, setTurn] = useState(0)

  useEffect(() => {
    let wanted = true
    call<T>(url).then(
      (data) => wanted && setState({ url, data }),
      (error: ApiError) => wanted && setState({ url, error }),
    )
    return () => { wanted = false }
  }, [url, turn])

  const reload = useCallback(() => setTurn((n) => n + 1), [])
  const fresh = state.url === url
  return { data: fresh ? state.data : undefined, error: fresh ? state.error : undefined, reload }
}

export const pdfUrl = (file: string, version: number) => `/timesheets/${encodeURIComponent(file)}?v=${version}`
export const downloadUrl = (file: string) => `/timesheets/${encodeURIComponent(file)}?download=1`

export const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

/** "2026-12-11" as a local date, never shifted by a time zone. */
export const fromIso = (iso: string) => new Date(`${iso}T00:00`)
export const toIso = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
