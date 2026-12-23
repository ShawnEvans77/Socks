import { useId, useState } from 'react'
import { CloseButton, Icon } from './ui'
import { readDay, type Times } from './time'

// The day buttons and the hours row, shared by the timesheet and the employee form.

export type Look = 'worked' | 'off' | 'closed' | 'missed' | 'extra' | 'open'

interface TileProps {
  name: string
  date?: number
  /** Read out instead of the short name and date. */
  label: string
  state: string
  look: Look
  picked: boolean
  onPick: () => void
}

// The color alone says worked or off. Anything less usual gets its word.
const PLAIN: Look[] = ['worked', 'off', 'open']

export function DayTile({ name, date, label, state, look, picked, onPick }: TileProps) {
  return (
    <button type="button" className={`tile is-${look}`} aria-pressed={picked} aria-label={`${label}, ${state}`} onClick={onPick}>
      <span className="tile-name">{name}</span>
      {date !== undefined && <strong className="tile-date">{date}</strong>}
      {!PLAIN.includes(look) && <span className="tile-state">{state}</span>}
    </button>
  )
}

interface HoursProps {
  dayName: string
  times: Times
  onChange: (times: Times) => void
  /** Takes the whole day away. */
  onRemove: () => void
  /** The form was sent, so empty fields are now mistakes too. */
  sent: boolean
  serverError?: string
  autoFocus?: boolean
  /** Copies these hours to the days that are still empty. */
  same?: { label: string; copy: () => void }
}

const FIELDS = ['start', 'end', 'second start', 'second end']

/** One line: the hours, then an X that closes the second shift, or the day when there isn't one. */
export function Hours({ dayName, times, onChange, onRemove, sent, serverError, autoFocus, same }: HoursProps) {
  const id = useId()
  // The field being typed in shows exactly what was typed. The others show what
  // was understood, so "9" turns into "9 AM" when you leave it. A field turns red
  // only once you leave it, but one that is already red stays red until it reads right.
  const [typing, setTyping] = useState<{ at: number; text: string; red: boolean } | null>(null)
  const [second, setSecond] = useState(false)
  const [added, setAdded] = useState(false)
  // Hours copied from another day can bring a second shift with them.
  if (!second && (times[2] || times[3])) setSecond(true)
  const { shown, problem, problems } = readDay(times)
  const told = problems.filter((p) => sent || (!p.empty && (typing?.at !== p.at || typing.red)))
  const errors = problem ? told.map((p) => p.text) : serverError ? [serverError] : []
  const error = errors.length > 0
  const isWrong = (at: number) => (problem ? told.some((p) => p.at === at) : Boolean(serverError) && at === 0)

  const field = (at: number) => {
    const wrong = isWrong(at)
    return (
      <label className={`box time${wrong ? ' is-wrong' : ''}`}>
        <span className="prefix">{at % 2 ? 'End' : 'Start'}</span>
        <input
          type="text" autoComplete="off" spellCheck={false}
          value={typing?.at === at ? typing.text : shown[at]}
          aria-label={`${dayName}, ${FIELDS[at]}`} aria-describedby={wrong && error ? id : undefined} aria-invalid={wrong || undefined}
          autoFocus={at === 0 ? autoFocus : at === 2 && added}
          onFocus={(event) => event.target.select()}
          onChange={(event) => {
            setTyping({ at, text: event.target.value, red: typing?.at === at ? typing.red : wrong })
            onChange(times.with(at, event.target.value) as Times)
          }}
          onBlur={() => setTyping(null)}
        />
      </label>
    )
  }

  function close() {
    if (!second) return onRemove()
    setSecond(false)
    onChange([times[0], times[1], '', ''])
  }

  return (
    <>
      <div className="hours">
        <div className="shift">{field(0)}<i className="dash" />{field(1)}</div>
        {second ? <div className="shift">{field(2)}<i className="dash" />{field(3)}</div> : (
          <button type="button" className="add-shift" aria-label={`Add a second shift on ${dayName}`} onClick={() => { setAdded(true); setSecond(true) }}>
            <Icon name="plus" />Second shift
          </button>
        )}
        {same && !problem && <button type="button" className="pill-btn" onClick={same.copy}>{same.label}</button>}
      </div>
      <CloseButton label={second ? `Remove the second shift on ${dayName}` : `Remove ${dayName}`} onClick={close} />
      {error && (
        <ul id={id} role="alert" className="wrong time-notes">
          {errors.map((text) => <li key={text}><i className="mark" aria-hidden="true">!</i>{text}</li>)}
        </ul>
      )}
    </>
  )
}

export const isBlank = (times: Times) => times.every((text) => !text.trim())
export const isReady = (times: Times) => !readDay(times).problem

/** Of the days with hours to type: the ones ready, the ones still empty, and the
 * ready one the empty ones can copy, which is the last one typed in if it can be. */
export function sameHours<T extends { n: number; times: Times }>(days: T[], lastTyped: number | null) {
  const ready = days.filter(({ times }) => isReady(times))
  return {
    ready,
    blank: days.filter(({ times }) => isBlank(times)),
    source: ready.find(({ n }) => n === lastTyped) ?? ready[0],
  }
}

/** "Same for Monday", or "Same for the other 3 days". */
export const sameLabel = (blank: string[]) =>
  blank.length === 1 ? `Same for ${blank[0]}` : `Same for the other ${blank.length} days`
