import { useState } from 'react'
import { ApiError, fromIso, post, toIso, useData } from '../api'
import { Icon, Loading, Trouble, useTalk } from '../ui'
import { YearPicker } from './PayPeriods'

const say = (date: Date, options: Intl.DateTimeFormatOptions) => date.toLocaleDateString('en-US', options)

export function DaysOffPage() {
  const { data, error, reload } = useData<{ dates: string[]; missing?: string[] }>('/api/days-off')
  const talk = useTalk()
  const [today] = useState(() => toIso(new Date()))
  const [month, setMonth] = useState(() => { const now = new Date(); return new Date(now.getFullYear(), now.getMonth(), 1) })
  const [busy, setBusy] = useState('')
  const [yearToDelete, setYearToDelete] = useState('')
  if (error) return <Trouble error={error} />
  if (!data) return <Loading />

  const off = new Set(data.dates)
  const missing = data.missing ?? []
  const year = month.getFullYear()
  const length = new Date(year, month.getMonth() + 1, 0).getDate()
  const days = Array.from({ length }, (_, n) => new Date(year, month.getMonth(), n + 1))
  const thisYear = data.dates.filter((date) => date.startsWith(`${year}-`))
  const years = [...new Set(data.dates.map((date) => date.slice(0, 4)))]
  const chosenYear = years.includes(yearToDelete) ? yearToDelete : years[0] ?? ''
  const move = (step: number) => setMonth(new Date(year, month.getMonth() + step, 1))

  async function run(action: string, body: object) {
    try {
      talk.say((await post(`/api/days-off/${action}`, body)).message)
    } catch (problem) {
      talk.say((problem as ApiError).message, true)
    }
    reload()
  }

  async function toggle(iso: string) {
    if (busy) return
    setBusy(iso)
    await run(off.has(iso) ? 'delete' : 'add', { date: iso })
    setBusy('')
  }

  // A day may have been removed on purpose, so say which ones come back.
  async function restore() {
    const names = missing.map((iso) => say(fromIso(iso), { month: 'short', day: 'numeric', year: 'numeric' }))
    const title = `Restore ${names.length} ${names.length === 1 ? 'day' : 'days'} off?`
    if (await talk.confirm({ title, note: `${names.join('; ')}.`, action: 'Restore', safe: true })) run('restore', {})
  }

  return (
    <div className="page">
      <title>Days off - Socks</title>
      <header className="page-head">
        <div>
          <h1 className="title">Days off</h1>
          <p className="lead">Days the college is closed. Tap one to add or remove it.</p>
        </div>
      </header>

      <div className="days-off">
        <section className="card" aria-labelledby="month">
          <header className="month-head">
            <button type="button" className="round" aria-label="Month before" onClick={() => move(-1)}><Icon name="left" /></button>
            <h2 id="month" aria-live="polite">{say(month, { month: 'long', year: 'numeric' })}</h2>
            <button type="button" className="round" aria-label="Month after" onClick={() => move(1)}><Icon name="right" /></button>
          </header>
          <div className="calendar">
            {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((day) => <span key={day} className="calendar-head" aria-hidden="true">{day}</span>)}
            {days.map((date, n) => {
              const iso = toIso(date)
              return (
                <button
                  key={iso} type="button" className={`date${iso === today ? ' is-today' : ''}`}
                  style={n === 0 ? { gridColumnStart: date.getDay() + 1 } : undefined}
                  aria-pressed={off.has(iso)} aria-current={iso === today ? 'date' : undefined}
                  aria-label={`${say(date, { weekday: 'long', month: 'long', day: 'numeric' })}${off.has(iso) ? ', day off' : ''}`}
                  onClick={() => toggle(iso)}
                >
                  {date.getDate()}
                </button>
              )
            })}
          </div>
        </section>

        <section className="card" aria-labelledby="list">
          <h2 id="list">Closed in {year}</h2>
          {thisYear.length ? (
            <ul className="rows off-list">
              {thisYear.map((iso) => {
                const name = say(fromIso(iso), { weekday: 'short', month: 'short', day: 'numeric' })
                return (
                  <li key={iso} className="row">
                    <button type="button" className="off-name" aria-label={`Show ${name}`} onClick={() => setMonth(new Date(year, fromIso(iso).getMonth(), 1))}>{name}</button>
                    <button type="button" className="link" aria-label={`Remove ${name}`} onClick={() => toggle(iso)}>Remove</button>
                  </li>
                )
              })}
            </ul>
          ) : <p className="hint">None yet.</p>}
        </section>
      </div>

      {(missing.length > 0 || years.length > 0) && (
        <div className="card tools">
          {missing.length > 0 && <button type="button" className="btn" onClick={restore}>
            Restore {missing.length} missing {missing.length === 1 ? 'day' : 'days'} off
          </button>}
          {years.length > 0 && <YearPicker
            years={years} year={chosenYear} onYear={setYearToDelete}
            onDelete={async () => {
              if (await talk.confirm({ title: `Delete every day off in ${chosenYear}?`, note: "This can't be undone.", action: `Delete ${chosenYear}` })) {
                run('delete-year', { year: chosenYear })
              }
            }}
          />}
        </div>
      )}
    </div>
  )
}
