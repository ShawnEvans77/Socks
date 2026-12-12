import { Link, useSearchParams } from 'react-router'
import { downloadUrl, pdfUrl, post, useData, type ApiError, type Employee, type Home } from '../api'
import { HangingSocks } from '../Sock'
import { Icon, Loading, Trouble, useTalk } from '../ui'
import { clearDraft } from './Timesheet'

const daysLeft = (days: number) =>
  days === 0 ? 'today' : days === 1 ? 'tomorrow' : days > 1 ? `${days} days left` : days === -1 ? 'yesterday' : `${-days} days ago`

export function Week({ schedule }: { schedule: Employee['schedule'] }) {
  return (
    <span className="week">
      {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((day, n) => {
        const works = schedule[n]!.some(Boolean)
        return <i key={day} className={works ? 'on' : ''} aria-hidden={!works}>{day}</i>
      })}
    </span>
  )
}

export function HomePage() {
  const [params] = useSearchParams()
  const asked = params.get('period') ?? ''
  const { data, error, reload } = useData<Home>(`/api/home?period=${encodeURIComponent(asked)}`)
  const { say, confirm } = useTalk()
  if (error) return <Trouble error={error} />
  if (!data) return <Loading />

  const { employees, period, current, stillDue, saved } = data

  async function remove(file: string, name: string) {
    if (!await confirm({ title: `Delete ${name}?`, note: "This can't be undone." })) return
    try {
      say((await post('/api/timesheets/delete', { file })).message)
    } catch (problem) {
      say((problem as ApiError).message, true)
    }
    reload()
  }

  return (
    <div className="page home">
      <title>Timesheet generator - Socks</title>
      <HangingSocks names={[...employees.map((person) => person.name), 'sunday', 'holiday'].slice(0, 3)} size={140} />

      <div className="hero">
        <h1 className="display">Timesheet generator</h1>
        {period ? (
          <>
            <p className="now">{period.number === current ? 'Current pay period' : 'Pay period'}: <strong>#{period.number}, {period.range}</strong></p>
            {period.due && <p className="now">Due <strong>{period.due}</strong>{period.daysLeft !== null && <em>{daysLeft(period.daysLeft)}</em>}</p>}
          </>
        ) : data.hasPeriods && <p className="lead">Today isn't in a pay period.</p>}
        {period && period.number !== current && <Link className="link" to="/">Back to the current one</Link>}
      </div>

      {stillDue && (
        <p className="notice">
          <span><strong>{stillDue.range}</strong> is due {stillDue.daysLeft! > 1 ? stillDue.due : daysLeft(stillDue.daysLeft!)}.</span>
          <Link className="btn small" to={`/?period=${stillDue.number}`}>Make that one</Link>
        </p>
      )}

      {!employees.length || !data.hasPeriods ? (
        <section className="card empty">
          <h2>{employees.length ? 'No pay periods yet' : 'No employees yet'}</h2>
          {employees.length
            ? <Link className="btn go" to="/pay-periods">Add a pay period</Link>
            : <Link className="btn go" to="/employees/new">Add employee</Link>}
        </section>
      ) : (
        <ul className="people" aria-label="Employees">
          {employees.map((person) => (
            <li key={person.name}>
              <Link
                className="person"
                to={`/timesheet?${new URLSearchParams({ employee: person.name, ...(period && { period: String(period.number) }) })}`}
                onClick={() => period && clearDraft(person.name, period.number)}
              >
                <span className="person-text">
                  <strong>{person.name}</strong>
                  <span className={person.emplid ? '' : 'needed'}>{person.emplid ? `EMPLID ${person.emplid}` : 'EMPLID needed'}</span>
                </span>
                <span className="person-go">Start timesheet <Icon name="arrow" /></span>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {saved.length > 0 && (
        <section className="saved" aria-labelledby="saved">
          <h2 id="saved">Saved timesheets</h2>
          <ul className="card rows">
            {saved.map((sheet) => {
              const name = sheet.file
              return (
                <li key={sheet.file} className="row">
                  <strong>{name}</strong>
                  <span className="row-note">{sheet.owner && `${sheet.owner}, ${sheet.range}`}</span>
                  <span className="row-actions">
                    <a className="link" href={pdfUrl(sheet.file, sheet.version)} target="_blank" rel="noopener" aria-label={`Open ${name}`}>Open</a>
                    <a className="link" href={downloadUrl(sheet.file)} aria-label={`Download ${name}`}>Download</a>
                    <button type="button" className="link" aria-label={`Delete ${name}`} onClick={() => remove(sheet.file, name)}>Delete</button>
                  </span>
                </li>
              )
            })}
          </ul>
        </section>
      )}
    </div>
  )
}
