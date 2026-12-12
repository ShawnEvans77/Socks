import { useState } from 'react'
import { ApiError, fromIso, post, useData, type PayPeriods, type PeriodDates, type PeriodRow } from '../api'
import { Dialog, Field, focusFirstError, Icon, Loading, Trouble, useTalk } from '../ui'

type Editing = { number: string; isNew: boolean; values: PeriodDates }

export function PayPeriodsPage() {
  const { data, error, reload } = useData<PayPeriods>('/api/pay-periods')
  const { say, confirm } = useTalk()
  const [editing, setEditing] = useState<Editing | null>(null)
  const [year, setYear] = useState('')
  if (error) return <Trouble error={error} />
  if (!data) return <Loading />

  const { rows, years, missing, next } = data
  const past = rows.filter((row) => row.isPast)
  const chosenYear = years.includes(year) ? year : years[0] ?? ''

  async function run(action: string, body: object) {
    try {
      say((await post(`/api/pay-periods/${action}`, body)).message)
    } catch (problem) {
      say((problem as ApiError).message, true)
    }
    reload()
  }

  async function deleteYear() {
    const yes = await confirm({
      title: `Delete every pay period in ${chosenYear}?`,
      note: "Only pay periods that start and end in that year. This can't be undone.",
      action: `Delete ${chosenYear}`,
    })
    if (yes) run('delete-year', { year: chosenYear, confirm: true })
  }

  const list = (some: PeriodRow[]) => (
    <ul className="rows">
      {some.map((row) => (
        <li key={row.number} className={`row period-row${row.isCurrent ? ' is-now' : ''}`} aria-current={row.isCurrent ? 'date' : undefined}>
          <b className="number"><span className="sr-only">Pay period </span>{row.number}</b>
          <strong>{row.range}{row.isCurrent && <em className="tag">Now</em>}</strong>
          <span className="row-note">Due {row.due || 'not set'}, payday {row.pay || 'not set'}</span>
          <span className="row-actions">
            <button type="button" className="link" aria-label={`Edit pay period ${row.number}`}
              onClick={() => setEditing({ number: row.number, isNew: false, values: row.values })}>Edit</button>
          </span>
        </li>
      ))}
    </ul>
  )

  return (
    <div className="page">
      <title>Pay periods - Socks</title>
      <header className="page-head">
        <h1 className="title">Pay periods</h1>
        <button type="button" className="btn go" onClick={() => setEditing({ number: next.period, isNew: true, values: next })}>
          <Icon name="plus" />Add pay period
        </button>
      </header>

      <section className="card">
        {past.length > 0 && <details className="more"><summary>Earlier pay periods</summary>{list(past)}</details>}
        {rows.length ? list(rows.filter((row) => !row.isPast)) : <h2>No pay periods yet</h2>}
      </section>

      {(missing > 0 || years.length > 0) && (
        <details className="more">
          <summary>More</summary>
          <div className="card tools">
            {missing > 0 && (
              <button type="button" className="btn" onClick={() => run('restore', {})}>
                Restore {missing} missing pay {missing === 1 ? 'period' : 'periods'}
              </button>
            )}
            {years.length > 0 && <YearPicker years={years} year={chosenYear} onYear={setYear} onDelete={deleteYear} />}
          </div>
        </details>
      )}

      {editing && (
        <PeriodDialog
          editing={editing}
          onClose={() => setEditing(null)}
          onSaved={(message) => { setEditing(null); say(message); reload() }}
          onDelete={async () => {
            if (await confirm({ title: `Delete pay period ${editing.number}?`, note: "This can't be undone." })) {
              setEditing(null)
              run('delete', { period: editing.number })
            }
          }}
        />
      )}
    </div>
  )
}

interface YearPickerProps {
  years: string[]
  year: string
  onYear: (year: string) => void
  onDelete: () => void
}

export function YearPicker({ years, year, onYear, onDelete }: YearPickerProps) {
  return (
    <p className="year-picker">
      <select aria-label="Year to delete" value={year} onChange={(event) => onYear(event.target.value)}>
        {years.map((each) => <option key={each}>{each}</option>)}
      </select>
      <button type="button" className="btn danger-quiet" onClick={onDelete}>Delete year</button>
    </p>
  )
}

function endOf(start: string) {
  const date = fromIso(start)
  if (!start || Number.isNaN(date.getTime())) return ''
  date.setDate(date.getDate() + 13)
  return `Ends ${date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}`
}

interface PeriodDialogProps {
  editing: Editing
  onClose: () => void
  onSaved: (message: string) => void
  onDelete: () => void
}

function PeriodDialog({ editing, onClose, onSaved, onDelete }: PeriodDialogProps) {
  const [number, setNumber] = useState(editing.number)
  const [values, setValues] = useState<PeriodDates>(editing.values)
  const [problem, setProblem] = useState<{ field: string; text: string } | null>(null)
  const { isNew } = editing

  async function save() {
    try {
      const { start, due, pay } = values
      onSaved((await post(`/api/pay-periods/${isNew ? 'add' : 'edit'}`, { period: number, start, due, pay })).message)
    } catch (refused) {
      const { body, message } = refused as ApiError
      setProblem({ field: body.field ?? '', text: message })
      focusFirstError()
    }
  }

  const date = (key: keyof PeriodDates, label: string, hint?: string) => (
    <Field
      label={label} type="date" value={values[key]} hint={hint}
      error={problem?.field === key ? problem.text : ''}
      onChange={(value) => { setValues({ ...values, [key]: value }); setProblem(null) }}
    />
  )

  return (
    <Dialog title={isNew ? 'Add pay period' : `Pay period ${editing.number}`} onClose={onClose}>
      <form noValidate onSubmit={(event) => { event.preventDefault(); save() }}>
        {problem && !['period', 'start', 'due', 'pay'].includes(problem.field) && <p className="alert" role="alert">{problem.text}</p>}
        <div className="fields">
          {isNew && (
            <Field label="Number" type="number" value={number} error={problem?.field === 'period' ? problem.text : ''}
              onChange={(value) => { setNumber(value); setProblem(null) }} />
          )}
          {date('start', 'Start date', endOf(values.start))}
          {date('due', 'Timesheet due')}
          {date('pay', 'Payday')}
        </div>
        <div className="actions">
          {!isNew && <button type="button" className="link danger-text" onClick={onDelete}>Delete</button>}
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn go">{isNew ? 'Add' : 'Save'}</button>
        </div>
      </form>
    </Dialog>
  )
}
