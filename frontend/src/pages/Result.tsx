import { Link, Navigate, useLocation } from 'react-router'
import { downloadUrl, pdfUrl, type Made } from '../api'
import { Paper } from '../Paper'
import { Sock } from '../Sock'
import { Icon } from '../ui'

export function ResultPage() {
  // The browser keeps this through a refresh. Without it there is nothing to show.
  const made = useLocation().state as Made | null
  // A result kept from before the preview was drawn here has no marks.
  if (!made?.marks) return <Navigate to="/" replace />
  const { employee, period, total, weeks, lines, file, version, payday, marks } = made
  const pdf = pdfUrl(file, version)
  const again = new URLSearchParams({ employee, period: String(period.number), step: 'days' })

  return (
    <div className="page result">
      <title>{`${employee}, ${period.range} - Socks`}</title>
      <div className="confetti" aria-hidden="true">{Array.from({ length: 26 }, (_, n) => <i key={n} style={{ '--n': n } as React.CSSProperties} />)}</div>

      <div className="result-text">
        <h1 className="display">Thanks, {employee.split(' ')[0]}!</h1>
        <p className="lead">Your timesheet for {period.range} is ready.</p>

        <div className="total-card">
          <p className="total"><strong>{total}</strong> {total === 1 ? 'hour' : 'hours'}</p>
          <p className="total-weeks">{weeks.map((hours, n) => <span key={n}>Week {n + 1}<b>{hours}</b></span>)}</p>
          <Sock name={employee} size={150} />
        </div>

        <dl className="dates">
          {period.due && <div><dt>Due</dt><dd>{period.due}</dd></div>}
          {payday && <div><dt>Payday</dt><dd>{payday}</dd></div>}
        </dl>

        {lines.length > 0 && (
          <ul className="lines" aria-label="What changed">
            {lines.map(({ kind, text }) => <li key={text} className={`is-${kind}`}>{text}</li>)}
          </ul>
        )}

        <p className="actions">
          <a className="btn go" href={downloadUrl(file)}><Icon name="download" />Download PDF</a>
          <a className="btn" href={pdf} target="_blank" rel="noopener">Open PDF</a>
        </p>
        <p className="links">
          <Link className="link" to={`/timesheet?${again}`}>Change something</Link>
          <Link className="link" to="/">Make another</Link>
        </p>
      </div>

      <Paper marks={marks} />
    </div>
  )
}
