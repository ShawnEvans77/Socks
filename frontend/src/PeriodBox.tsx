import { useEffect, useRef, useState } from 'react'
import type { Period, PeriodChoice } from './api'
import { matching, plainNumber } from './period'
import { focusFirstError, Icon } from './ui'

interface Props {
  choices: PeriodChoice[]
  /** The period to begin with. */
  first?: Period
  /** Gets the start date of the picked one. */
  onPick: (start: string) => void
}

/** Type a pay period. The ones that fit are listed on hover, and while
 * the cursor is in the box. */
export function PeriodBox({ choices, first, onPick }: Props) {
  const sorted = [...choices].sort((a, b) => a.start.localeCompare(b.start))
  const [text, setText] = useState(String(first?.number ?? ''))
  // Every period is listed until something is typed.
  const [typed, setTyped] = useState(false)
  const [focused, setFocused] = useState(false)
  const [hovered, setHovered] = useState(false)
  const [escaped, setEscaped] = useState(false)
  const open = (focused || hovered) && !escaped
  const [arrowed, setArrowed] = useState<string | null>(first?.start ?? null)
  const [error, setError] = useState('')
  const list = useRef<HTMLUListElement>(null)

  const shown = typed ? matching(text, sorted) : sorted
  const exact = shown.filter((choice) => String(choice.number) === plainNumber(text))
  // Never guess between several: two years can have the same number.
  const only = exact.length ? exact : typed ? shown : []
  const chosen = arrowed ?? (only.length === 1 ? only[0]!.start : null)
  const choice = shown.find(({ start }) => start === chosen)

  useEffect(() => {
    const box = list.current
    const row = box?.querySelector<HTMLElement>('[aria-selected="true"]') ?? box?.querySelector<HTMLElement>('[data-start]')
    if (box && row) box.scrollTop = row.offsetTop - (box.clientHeight - row.offsetHeight) / 2
  }, [chosen, shown.length, open])

  function move(step: number) {
    if (!shown.length) return
    const at = shown.findIndex(({ start }) => start === chosen)
    const next = at < 0 ? (step > 0 ? 0 : shown.length - 1) : Math.min(shown.length - 1, Math.max(0, at + step))
    setArrowed(shown[next]!.start)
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
              id="period" value={text} autoComplete="off"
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
                  {shown.map(({ number, start, range, due, now }) => (
                    <li key={start} id={`period-${start}`} role="option" aria-selected={start === chosen}
                      data-start={start === first?.start ? '' : undefined} onClick={() => onPick(start)}>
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
