import { useEffect, useRef, useState } from 'react'
import type { PeriodChoice } from './api'
import { fromIso } from './api'
import { focusFirstError, Icon } from './ui'

/** Periods that fit what is typed so far: a number, a date in it ("12/3"), or a month. */
function matching(text: string, choices: PeriodChoice[]) {
  const typed = text.trim().replace(/^#/, '').toLowerCase()
  const date = /^(\d{1,2})\/(\d{0,2})$/.exec(typed)
  if (!date) {
    return choices.filter(({ number, range }) => String(number).startsWith(typed) || (/[a-z]/.test(typed) && range.toLowerCase().includes(typed)))
  }
  return choices.filter((choice) => Array.from({ length: 14 }, (_, n) => {
    const day = fromIso(choice.start)
    day.setDate(day.getDate() + n)
    return day.getMonth() + 1 === Number(date[1]) && (!date[2] || day.getDate() === Number(date[2]))
  }).includes(true))
}

interface Props {
  choices: PeriodChoice[]
  /** The period to start on. */
  start?: number
  onPick: (number: number) => void
}

/** Type a pay period. The ones that fit are listed on hover, and while
 * the cursor is in the box. */
export function PeriodBox({ choices, start, onPick }: Props) {
  const sorted = [...choices].sort((a, b) => a.start.localeCompare(b.start))
  const [text, setText] = useState(String(start ?? ''))
  // Every period is listed until something is typed.
  const [typed, setTyped] = useState(false)
  const [focused, setFocused] = useState(false)
  const [hovered, setHovered] = useState(false)
  const [escaped, setEscaped] = useState(false)
  const open = (focused || hovered) && !escaped
  const [arrowed, setArrowed] = useState<number | null>(null)
  const [error, setError] = useState('')
  const list = useRef<HTMLUListElement>(null)

  const shown = typed ? matching(text, sorted) : sorted
  const exact = shown.find((choice) => String(choice.number) === text.trim().replace(/^#/, ''))
  // Never guess between several: only an exact number or a single match counts.
  const chosen = arrowed ?? exact?.number ?? (typed && shown.length === 1 ? shown[0]!.number : null)
  const choice = shown.find(({ number }) => number === chosen)

  useEffect(() => {
    const box = list.current
    const row = box?.querySelector<HTMLElement>('[aria-selected="true"]') ?? box?.querySelector<HTMLElement>('[data-start]')
    if (box && row) box.scrollTop = row.offsetTop - (box.clientHeight - row.offsetHeight) / 2
  }, [chosen, shown.length, open])

  function move(step: number) {
    if (!shown.length) return
    const at = shown.findIndex((choice) => choice.number === chosen)
    const next = at < 0 ? (step > 0 ? 0 : shown.length - 1) : Math.min(shown.length - 1, Math.max(0, at + step))
    setArrowed(shown[next]!.number)
    setText(String(shown[next]!.number))
    setError('')
    setEscaped(false)
  }

  return (
    <form
      className="period-box" noValidate
      onSubmit={(event) => {
        event.preventDefault()
        if (chosen !== null) return onPick(chosen)
        setError(!text.trim() ? 'Type a pay period.' : shown.length ? 'Pick one from the list.' : "That isn't a saved pay period.")
        setEscaped(false)
        focusFirstError()
      }}
    >
      <div className="period-entry">
        <div
          className="period-hover"
          onPointerEnter={(event) => { if (event.pointerType === 'mouse') { setHovered(true); setEscaped(false) } }}
          onPointerLeave={() => setHovered(false)}
        >
          <span className={`box${error ? ' is-wrong' : ''}`}>
            <input
              id="period" value={text} autoComplete="off" placeholder="22 or 12/3"
              role="combobox" aria-expanded={open} aria-controls="periods" aria-autocomplete="list"
              aria-activedescendant={open && chosen !== null ? `period-${chosen}` : undefined}
              aria-invalid={error ? true : undefined} aria-describedby="period-error"
              onFocus={(event) => { setFocused(true); setEscaped(false); event.target.select() }}
              onClick={() => setEscaped(false)}
              onChange={(event) => { setText(event.target.value); setTyped(true); setEscaped(false); setArrowed(null); setError('') }}
              onBlur={() => setFocused(false)}
              onKeyDown={(event) => {
                if (event.key === 'Escape') setEscaped(true)
                if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return
                event.preventDefault()
                move(event.key === 'ArrowDown' ? 1 : -1)
              }}
            />
          </span>
          {open && (
            // Holding the mouse down here must not take the keyboard from the box.
            <div className="period-menu" onMouseDown={(event) => event.preventDefault()}>
              <div>
                <ul id="periods" role="listbox" aria-label="Pay periods" ref={list}>
                  {shown.map(({ number, range, due, now }) => (
                    <li key={number} id={`period-${number}`} role="option" aria-selected={number === chosen}
                      data-start={number === start ? '' : undefined} onClick={() => onPick(number)}>
                      <b>#{number}</b>
                      <strong>{range}{now && <em className="tag">Now</em>}</strong>
                      {due && <span>Due {due}</span>}
                    </li>
                  ))}
                  {!shown.length && <li className="none" role="presentation">No pay period matches that.</li>}
                </ul>
              </div>
            </div>
          )}
        </div>
        <button className="btn go" type="submit">Continue <Icon name="arrow" /></button>
      </div>
      {error && <p id="period-error" className="wrong" role="alert">{error}</p>}
      {choice && !error && (
        <p className="found"><strong>{choice.range}</strong>{choice.due && <span>Due {choice.due}</span>}</p>
      )}
    </form>
  )
}
