import { Link, useSearchParams } from 'react-router'
import { downloadUrl, fromIso, pdfUrl, post, useData, type ApiError, type Employee, type Home, type Period } from '../api'
import { ClothesLine, Sock } from '../Sock'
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

/** One stitch for each of the 14 days, filled in as they pass. */
function Stitches({ period }: { period: Period }) {
  const passed = Math.floor((Date.now() - fromIso(period.start).getTime()) / 86_400_000)
  return (
    <span className="stitches" aria-hidden="true">
      {Array.from({ length: 14 }, (_, n) => <i key={n} className={n < passed ? 'past' : n === passed ? 'now' : ''} />)}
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
    if (!await confirm({ title: `Delete the timesheet for ${name}?`, note: "This can't be undone." })) return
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
      <ClothesLine names={employees.map((person) => person.name)} />

      <div className="hero">
        <h1 className="display">Timesheet generator</h1>
        {period ? (
          <>
            <p className="now">{period.number === current ? 'Current pay period' : 'Pay period'}: <strong>#{period.number}, {period.range}</strong></p>
            <Stitches period={period} />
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
        <ul className={`people${employees.length === 1 ? ' is-one' : ''}`} aria-label="Employees">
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
                <Sock name={person.name} size={104} />
                <span className="person-go">Start timesheet <i><Icon name="arrow" /></i></span>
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
              const name = sheet.owner ? `${sheet.owner}, ${sheet.range}` : sheet.file
              return (
                <li key={sheet.file} className="row">
                  <strong>{sheet.owner || sheet.file}</strong>
                  <span className="row-note">{sheet.range}</span>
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
