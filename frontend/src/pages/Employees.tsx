import { Link } from 'react-router'
import { useData, WEEKDAYS, type Employee, type Employees } from '../api'
import { Sock } from '../Sock'
import { sayHours } from '../time'
import { Icon, Loading, Trouble } from '../ui'

function Week({ schedule }: Pick<Employee, 'schedule'>) {
  return (
    <span className="week">
      {WEEKDAYS.map((day, n) => {
        const works = schedule[n]!.some(Boolean)
        return <i key={day} className={works ? 'on' : ''} aria-hidden={!works}>{day.slice(0, 3)}</i>
      })}
    </span>
  )
}

export function EmployeesPage() {
  const { data, error } = useData<Employees>('/api/employees')
  if (error) return <Trouble error={error} />
  if (!data) return <Loading />
  return (
    <div className="page">
      <title>Employees - Socks</title>
      <header className="page-head">
        <h1 className="title">employees</h1>
        <Link className="btn go" to="/employees/new"><Icon name="plus" />Add employee</Link>
      </header>
      {data.employees.length ? (
        <ul className="staff">
          {data.employees.map((person) => (
            <li key={person.name}>
              <Link className="staff-card" to={`/employees/edit?${new URLSearchParams({ name: person.name })}`}>
                <span className="badge"><Sock name={person.name} size={60} /></span>
                <span className="staff-text">
                  <strong>{person.name}</strong>
                  <span>{sayHours(person.hours)} a week</span>
                </span>
                {!person.emplid && <span className="tag is-needed">EMPLID needed</span>}
                <Week schedule={person.schedule} />
              </Link>
            </li>
          ))}
        </ul>
      ) : <section className="card empty"><h2>No employees yet</h2></section>}
    </div>
  )
}
