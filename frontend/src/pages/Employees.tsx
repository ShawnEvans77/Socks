import { Link } from 'react-router'
import { useData, type Employees } from '../api'
import { Sock } from '../Sock'
import { sayHours } from '../time'
import { Icon, Loading, Trouble } from '../ui'
import { Week } from './Home'

export function EmployeesPage() {
  const { data, error } = useData<Employees>('/api/employees')
  if (error) return <Trouble error={error} />
  if (!data) return <Loading />
  return (
    <div className="page">
      <title>Employees - Socks</title>
      <header className="page-head">
        <h1 className="title">Employees</h1>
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
                  <span>{sayHours(person.hours)} a week{!person.emplid && <em className="needed">EMPLID needed</em>}</span>
                </span>
                <span className="staff-edit">Edit</span>
                <Week schedule={person.schedule} />
              </Link>
            </li>
          ))}
        </ul>
      ) : <section className="card empty"><h2>No employees yet</h2><p>Add someone and their usual hours fill in by themselves.</p></section>}
    </div>
  )
}
