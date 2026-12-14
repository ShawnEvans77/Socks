import { Link, useSearchParams } from 'react-router'
import { useData, type Home } from '../api'
import { Sock } from '../Sock'
import { Loading, Trouble } from '../ui'
import { clearDraft } from './Timesheet'

const dueWhen = ({ daysLeft, due }: { daysLeft: number | null; due: string }) =>
  daysLeft === 0 ? 'today' : daysLeft === 1 ? 'tomorrow' : due

export function StartPage() {
  const [params] = useSearchParams()
  const asked = params.get('period') ?? ''
  const { data, error } = useData<Home>(`/api/home?period=${encodeURIComponent(asked)}`)
  if (error) return <Trouble error={error} />
  if (!data) return <Loading />

  const { employees, period, current, stillDue, hasPeriods } = data
  if (!employees.length || !hasPeriods) {
    return (
      <div className="page start">
        <title>Start - Socks</title>
        <h1 className="display">{employees.length ? 'no pay periods yet' : 'no employees yet'}</h1>
        {employees.length
          ? <Link className="btn go" to="/pay-periods">Add a pay period</Link>
          : <Link className="btn go" to="/employees/new">Add employee</Link>}
      </div>
    )
  }

  return (
    <div className="page start">
      <title>Start - Socks</title>
      <h1 className="display">whose timesheet?</h1>

      {stillDue && (
        <p className="start-period is-due">
          <span><strong>{stillDue.range}</strong> is due {dueWhen(stillDue)}</span>
          <Link className="btn small" to={`/start?period=${stillDue.number}`}>Make that one</Link>
        </p>
      )}
      {period && period.number !== current && (
        <p className="start-period">
          <strong>{period.range}</strong>
          {current !== null && <Link className="link" to="/start">Back to the current one</Link>}
        </p>
      )}

      <ul className={`start-people${employees.length > 8 ? ' is-many' : ''}`} aria-label="Employees">
        {employees.map((person) => (
          <li key={person.name}>
            <Link
              className="start-person"
              to={`/timesheet?${new URLSearchParams({ employee: person.name, ...(period && { period: String(period.number) }) })}`}
              onClick={() => period && clearDraft(person.name, period.number)}
            >
              <Sock name={person.name} />
              <strong>{person.name}</strong>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}
