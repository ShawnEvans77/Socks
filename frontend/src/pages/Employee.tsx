import { useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { ApiError, post, useData, WEEKDAYS, type Employee, type Employees, type Refusal } from '../api'
import { DayTile, Hours, isBlank, sameHours, sameLabel } from '../days'
import { detailProblem, type Detail } from '../details'
import { Sock } from '../Sock'
import { addHours, NO_TIMES, readDay, type Times } from '../time'
import { Field, focusFirstError, Icon, Loading, Rolling, Trouble, useHere, useTalk } from '../ui'

/** Adding someone and editing them are the same page. */
export function EmployeePage() {
  const [params] = useSearchParams()
  const name = params.get('name')
  const { data, error } = useData<Employees>('/api/employees')
  if (error) return <Trouble error={error} />
  if (!data) return <Loading />
  const employee = data.employees.find((person) => person.name.toLowerCase() === name?.trim().toLowerCase())
  if (name !== null && !employee) return <Trouble error={new ApiError(404, { error: "That person isn't in Socks." })} />
  return <Form key={employee?.name} employee={employee} {...data} />
}

function Form({ employee, defaults }: Employees & { employee?: Employee }) {
  const navigate = useNavigate()
  // The welcome sends the first person here, and they go on to start after.
  const after = useSearchParams()[0].get('then') === 'start' ? '/start' : '/employees'
  const { say, confirm } = useTalk()
  const here = useHere()
  const [values, setValues] = useState<Record<Detail, string>>({
    first: employee?.first ?? '',
    last: employee?.last ?? '',
    emplid: employee?.emplid ?? '',
    payRate: employee?.payRate ?? defaults.payRate,
    department: employee?.department ?? defaults.department,
    deptNumber: employee?.deptNumber ?? defaults.deptNumber,
    extension: employee?.extension ?? defaults.extension,
  })
  const [days, setDays] = useState(() =>
    (employee?.schedule ?? WEEKDAYS.map(() => NO_TIMES)).map((times) => ({ times, picked: times.some(Boolean) })))
  const [errors, setErrors] = useState<Refusal>({})
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)
  const justPicked = useRef<number | null>(null)
  const lastTyped = useRef<number | null>(null)

  const picked = days.flatMap((day, n) => (day.picked ? [{ ...day, n }] : []))
  const { ready, blank, source } = sameHours(picked, lastTyped.current)
  const total = addHours(ready.map((day) => readDay(day.times).hours))

  function setDay(n: number, change: Partial<{ times: Times; picked: boolean }>) {
    setDays(days.map((day, at) => (at === n ? { ...day, ...change } : day)))
    if (errors.dayErrors) setErrors({ ...errors, dayErrors: undefined })
  }
  function toggle(n: number) {
    justPicked.current = n
    setDay(n, { picked: !days[n]!.picked })
  }

  // Checked as it is typed. What was saved before there were limits can stay.
  const problemWith = (key: Detail) => (values[key] === employee?.[key] ? '' : detailProblem(key, values[key]))

  const field = (key: Detail, label: string, extra: Partial<Parameters<typeof Field>[0]> = {}) => (
    <Field
      label={label} value={values[key]} error={problemWith(key) || errors.errors?.[key]} {...extra}
      onChange={(value) => {
        setValues({ ...values, [key]: value })
        if (errors.errors?.[key]) setErrors({ ...errors, errors: { ...errors.errors, [key]: '' } })
      }}
    />
  )

  async function save() {
    setSent(true)
    const missing: Record<string, string> = {}
    if ((!employee || employee.first) && !values.first.trim()) missing.first = 'Type a first name.'
    if (!values.last.trim()) missing.last = 'Type a last name.'
    if ((!employee || employee.emplid) && !values.emplid.trim()) missing.emplid = 'Type the EMPLID.'
    const wrong = (Object.keys(values) as Detail[]).some(problemWith)
    if (wrong || Object.keys(missing).length || ready.length < picked.length) {
      setErrors({ errors: missing })
      focusFirstError()
      return
    }
    setBusy(true)
    try {
      const { message } = await post(`/api/employees/${employee ? 'edit' : 'add'}`, {
        ...values, name: employee?.name,
        schedule: days.map((day) => (day.picked ? readDay(day.times).shown : NO_TIMES)),
      })
      say(message)
      if (here.current) navigate(after)
    } catch (problem) {
      const refusal = problem as ApiError
      setErrors(refusal.body)
      if (refusal.body.error) say(refusal.message, true)
      setBusy(false)
      focusFirstError()
    }
  }

  async function remove() {
    if (!await confirm({ title: `Delete ${employee!.name}?`, note: "This can't be undone. Saved timesheets stay." })) return
    try {
      say((await post('/api/employees/delete', { name: employee!.name })).message)
      if (here.current) navigate('/employees')
    } catch (problem) {
      say((problem as ApiError).message, true)
    }
  }

  const name = `${values.first} ${values.last}`.trim()
  return (
    <form className="page employee" noValidate onSubmit={(event) => { event.preventDefault(); save() }}>
      <title>{`${employee?.name ?? 'Add employee'} - Socks`}</title>
      <header className="employee-head">
        <span className="badge is-big"><Sock name={name} size={104} key={name} className="pop" /></span>
        <h1 className="title">{name || 'Who is it?'}</h1>
      </header>

      <section className="card fields is-person" aria-label="Details">
        {field('first', 'First name', { autoFocus: !employee })}
        {field('last', 'Last name')}
        {field('emplid', 'EMPLID', { numeric: true })}
        {field('payRate', 'Hourly pay', { prefix: '$', numeric: true })}
        {field('department', 'Department')}
        {field('deptNumber', 'Dept number')}
        {field('extension', 'Extension', { numeric: true })}
      </section>

      <section className="card" aria-labelledby="days">
        <h2 id="days">Which days do they work?</h2>
        <div className="tiles is-week" role="group" aria-labelledby="days">
          {days.map((day, n) => (
            <DayTile
              key={n} name={WEEKDAYS[n]!.slice(0, 3)} label={WEEKDAYS[n]!} state={day.picked ? 'Works' : 'Off'}
              look={day.picked ? 'worked' : 'off'} picked={day.picked} onPick={() => toggle(n)}
            />
          ))}
        </div>
        <div className="day-rows">
          {picked.map(({ n, times }) => (
            <section key={n} className="day-row" aria-label={WEEKDAYS[n]}>
              <h3>{WEEKDAYS[n]}</h3>
              <Hours
                dayName={WEEKDAYS[n]!} times={times} sent={sent} serverError={errors.dayErrors?.[n]}
                autoFocus={justPicked.current === n}
                onChange={(next) => { lastTyped.current = n; setDay(n, { times: next }) }} onRemove={() => toggle(n)}
                same={source?.n === n && blank.length ? {
                  label: sameLabel(blank.map((day) => WEEKDAYS[day.n]!)),
                  copy: () => setDays(days.map((day) =>
                    (day.picked && isBlank(day.times) ? { ...day, times: readDay(times).shown } : day))),
                } : undefined}
              />
            </section>
          ))}
        </div>
      </section>

      {employee && (
        <div className="actions tools">
          <button type="button" className="btn danger-quiet" onClick={remove}>Delete employee</button>
        </div>
      )}

      <div className="dock">
        <Link className="round" to="/employees" aria-label="Back"><Icon name="back" /></Link>
        <p className="dock-total"><strong><Rolling value={total} /></strong> {total === 1 ? 'hour' : 'hours'} a week</p>
        <button className="btn go" type="submit" disabled={busy}>{employee ? 'Save' : 'Add employee'} <Icon name="check" /></button>
      </div>
    </form>
  )
}
