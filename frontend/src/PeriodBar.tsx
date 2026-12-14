import { useEffect, useRef } from 'react'
import { Link, useLocation } from 'react-router'
import { fromIso, type PeriodChoice } from './api'
import { Icon } from './ui'

/** Which arrow was pressed to get here, if one was. */
export const useStepped = () => (useLocation().state as { stepped?: 'back' | 'on' } | null)?.stepped

interface Props {
  choices: PeriodChoice[]
  /** The pay period the timesheet is for. */
  number: number
  to: (number: number) => string
  /** Where the whole list is. */
  listUrl: string
}

/** Says which pay period the timesheet is for, steps to the one before or after, and opens the list. */
export function PeriodBar({ choices, number, to, listUrl }: Props) {
  const sorted = [...choices].sort((a, b) => a.start.localeCompare(b.start))
  const at = sorted.findIndex((choice) => choice.number === number)
  const shown = sorted[at]!
  const state = shown.now ? 'Now' : fromIso(shown.start) > new Date() ? 'Upcoming' : 'Past'

  // Each period is a fresh page, so give the keyboard back to the arrow that was pressed.
  const stepped = useStepped()
  const bar = useRef<HTMLElement>(null)
  useEffect(() => {
    if (stepped) bar.current?.querySelector<HTMLElement>(`a[data-step="${stepped}"]`)?.focus({ preventScroll: true })
  }, [stepped])

  const arrow = (step: 'back' | 'on') => {
    const other = sorted[at + (step === 'back' ? -1 : 1)]
    const icon = <Icon name={step === 'back' ? 'left' : 'right'} />
    if (!other) return <span className="period-step is-end">{icon}</span>
    const label = `${step === 'back' ? 'Previous' : 'Next'} pay period, ${other.range}`
    return (
      <Link className="period-step" to={to(other.number)} replace state={{ stepped: step }} data-step={step} title={label} aria-label={label}>
        {icon}
      </Link>
    )
  }

  return (
    <section className="period-bar" aria-label="Pay period for this timesheet" ref={bar}>
      {arrow('back')}
      <div className={`period-shown${stepped ? ` came-${stepped}` : ''}`}>
        <p>Pay period #{number}<em className={`tag is-${state.toLowerCase()}`}>{state}</em></p>
        <strong>{shown.range}</strong>
      </div>
      {arrow('on')}
      <Link className="btn" to={listUrl}>Change pay period</Link>
    </section>
  )
}
