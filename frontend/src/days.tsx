import { useId, useState } from 'react'
import { Icon } from './ui'
import { HINT, readDay, type Times } from './time'

// The day buttons and the hours row, shared by the timesheet and the employee form.

export type Look = 'worked' | 'off' | 'closed' | 'missed' | 'extra' | 'open'

interface TileProps {
  name: string
  date?: number
  month?: string
  /** Read out instead of the short name and date. */
  label: string
  state: string
  look: Look
  picked: boolean
  onPick: () => void
}

export function DayTile({ name, date, month, label, state, look, picked, onPick }: TileProps) {
  return (
    <button type="button" className={`tile is-${look}`} aria-pressed={picked} aria-label={`${label}, ${state}`} onClick={onPick}>
      <span className="tile-name">{name}</span>
      {date !== undefined && <strong className="tile-date">{date}</strong>}
      {month && <span className="tile-month">{month}</span>}
      <span className="tile-state">{state}</span>
    </button>
  )
}

interface HoursProps {
  dayName: string
  times: Times
  onChange: (times: Times) => void
  /** The form was sent, so empty fields are now mistakes too. */
  sent: boolean
  serverError?: string
  autoFocus?: boolean
  /** Copies these hours to the days that are still empty. */
  same?: { label: string; copy: () => void }
}

const FIELDS = ['Start', 'End', 'Second start', 'Second end']

export function Hours({ dayName, times, onChange, sent, serverError, autoFocus, same }: HoursProps) {
  const id = useId()
  // The field being typed in shows exactly what was typed. The others show what
  // was understood, so "9" turns into "9 AM" when you leave it.
  const [typing, setTyping] = useState<{ at: number; text: string } | null>(null)
  const [second, setSecond] = useState(Boolean(times[2] || times[3]))
  const { shown, said, problem } = readDay(times)
  const tell = problem && (sent || (!problem.empty && !typing)) ? problem : null
  const line = tell?.text ?? (problem ? HINT : serverError || said)

  const type = (at: number, text: string) => {
    setTyping({ at, text })
    onChange(times.with(at, text) as Times)
  }

  const field = (at: number) => (
    <label key={at}>
      {FIELDS[at]}
      <input
        className="time" type="text" autoComplete="off" spellCheck={false}
        value={typing?.at === at ? typing.text : shown[at]}
        aria-label={`${dayName}, ${FIELDS[at]!.toLowerCase()}`} aria-describedby={id}
        aria-invalid={tell?.at === at || (serverError && !problem && at === 0) ? true : undefined}
        autoFocus={autoFocus && at === 0}
        onFocus={(event) => event.target.select()}
        onChange={(event) => type(at, event.target.value)}
        onBlur={() => setTyping(null)}
      />
    </label>
  )

  return (
    <div className="hours">
      <div className="hours-fields">
        <div className="shift">{field(0)}<i className="dash" />{field(1)}</div>
        {second && <div className="shift">{field(2)}<i className="dash" />{field(3)}</div>}
      </div>
      <p id={id} role="status" className={tell || (!problem && serverError) ? 'said wrong' : problem ? 'said hint' : 'said'}>{line}</p>
      <p className="hours-more">
        <button
          type="button" className="link"
          onClick={() => {
            if (second) onChange([times[0], times[1], '', ''])
            setSecond(!second)
          }}
        >
          {second ? 'Remove second shift' : 'Add a second shift'}
        </button>
        {same && !problem && (
          <button type="button" className="pill-btn" onClick={same.copy}><Icon name="check" />{same.label}</button>
        )}
      </p>
    </div>
  )
}

export const isBlank = (times: Times) => times.every((text) => !text.trim())
export const isReady = (times: Times) => !readDay(times).problem

/** "Same hours for Monday", or for "the other 3 days". */
export const sameLabel = (blank: string[]) =>
  blank.length === 1 ? `Same hours for ${blank[0]}` : `Same hours for the other ${blank.length} days`
