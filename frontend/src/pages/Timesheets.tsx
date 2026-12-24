import { Link } from 'react-router'
import { downloadUrl, pdfUrl, post, useData, type ApiError, type Saved, type Timesheets } from '../api'
import { Sock } from '../Sock'
import { Icon, Loading, Trouble, useTalk } from '../ui'

/** The timesheets of each pay period together, and any other PDFs last. */
function byPeriod(sheets: Saved[]) {
  const groups = new Map<string | null, Saved[]>()
  for (const sheet of sheets) groups.set(sheet.start, [...groups.get(sheet.start) ?? [], sheet])
  const others = groups.get(null)
  groups.delete(null)
  return [...groups.values(), ...(others ? [others] : [])]
    .map((group) => group.sort((a, b) => (a.owner || a.file).localeCompare(b.owner || b.file)))
}

export function TimesheetsPage() {
  const { data, error, reload } = useData<Timesheets>('/api/timesheets')
  const { say, confirm } = useTalk()
  if (error) return <Trouble error={error} />
  if (!data) return <Loading />

  async function remove({ file, owner, range }: Saved) {
    const title = owner ? `Delete ${owner}'s timesheet for ${range}?` : `Delete ${file}?`
    if (!await confirm({ title, note: "This can't be undone." })) return
    try {
      say((await post('/api/timesheets/delete', { file })).message)
    } catch (problem) {
      say((problem as ApiError).message, true)
    }
    reload()
  }

  return (
    <div className="page">
      <title>Timesheets - Socks</title>
      <header className="page-head">
        <h1 className="title">timesheets</h1>
        <Link className="btn go" to="/start"><Icon name="plus" />New timesheet</Link>
      </header>

      {byPeriod(data.timesheets).map((group) => {
        const { number, start, range } = group[0]!
        return (
          <section key={start} className="sheets">
            {number === null
              ? <h2>other files</h2>
              : <h2>pay period {number}<span>{range}</span></h2>}
            <ul className="card">
              {group.map((sheet) => {
                const name = sheet.owner || sheet.file
                const spoken = sheet.owner ? `${name}, ${range}` : name
                return (
                  <li key={sheet.file} className="sheet-row">
                    {sheet.owner ? <Sock name={name} size={48} /> : <i />}
                    <strong>{name}</strong>
                    <span className="sheet-actions">
                      <a className="link" href={pdfUrl(sheet.file, sheet.version)} target="_blank" rel="noopener" aria-label={`Open ${spoken}`}>Open</a>
                      <a className="link" href={downloadUrl(sheet.file)} download aria-label={`Download ${spoken}`}>Download</a>
                      <button type="button" className="link" aria-label={`Delete ${spoken}`} onClick={() => remove(sheet)}>Delete</button>
                    </span>
                  </li>
                )
              })}
            </ul>
          </section>
        )
      })}

      {!data.timesheets.length && <section className="card empty"><h2>No timesheets yet</h2></section>}
    </div>
  )
}
