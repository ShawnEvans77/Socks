import { useState } from 'react'
import { ApiError, fromIso, post, useData, type PayPeriods, type PeriodDates } from '../api'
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

  const list = (
    <table className="periods">
      <thead>
        <tr>
          <th scope="col">Period</th>
          <th scope="col">Start</th>
          <th scope="col">End</th>
          <th scope="col">Due</th>
          <th scope="col">Payday</th>
          <td />
        </tr>
      </thead>
      <tbody>
        {rows.map(({ number, end, isCurrent, values }) => (
          <tr key={number} className={isCurrent ? 'is-now' : undefined} aria-current={isCurrent ? 'date' : undefined}>
            <th scope="row">{number}{isCurrent && <em className="tag">Now</em>}</th>
            <td data-label="Start">{fullDate(values.start)}</td>
            <td data-label="End">{fullDate(end)}</td>
            <td data-label="Due">{fullDate(values.due) || 'Not set'}</td>
            <td data-label="Payday">{fullDate(values.pay) || 'Not set'}</td>
            <td className="period-edit">
              <button type="button" className="link" aria-label={`Edit pay period ${number}`}
                onClick={() => setEditing({ number, isNew: false, values })}>Edit</button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )

  return (
    <div className="page">
      <title>Pay periods - Socks</title>
      <header className="page-head">
        <h1 className="title">pay periods</h1>
        <button type="button" className="btn go" onClick={() => setEditing({ number: next.period, isNew: true, values: next })}>
          <Icon name="plus" />Add pay period
        </button>
      </header>

      <section className="card">
        {rows.length ? list : <h2>No pay periods yet</h2>}
      </section>

      {(missing > 0 || years.length > 0) && (
        <div className="card tools">
          {missing > 0 && (
            <button type="button" className="btn" onClick={() => run('restore', {})}>
              Restore {missing} missing pay {missing === 1 ? 'period' : 'periods'}
            </button>
          )}
          {years.length > 0 && <YearPicker years={years} year={chosenYear} onYear={setYear} onDelete={deleteYear} />}
        </div>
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

/** "Apr 5, 2026". Always with the year, since pay periods run into the next one. */
function fullDate(iso: string, daysLater = 0) {
  const date = fromIso(iso)
  if (!iso || Number.isNaN(date.getTime())) return ''
  date.setDate(date.getDate() + daysLater)
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

function endOf(start: string) {
  const end = fullDate(start, 13)
  return end && `Ends ${end}`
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
