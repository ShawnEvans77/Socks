import { useEffect, useState } from 'react'
import { ApiError, post, useData, type Settings, type Update } from './api'
import { Dialog, Icon, useTalk } from './ui'

declare global {
  /** Only in the desktop window (desktop/window.py, Shell). */
  interface Window { pywebview?: { api?: { update?: () => Promise<string> } } }
}

// A check from the version panel tells the header's update button to look again.
const CHECKED = 'socks update checked'

/** Install a newer Socks, when this is the window of an installed copy. Otherwise open the
 * release. install() gives back what went wrong, if anything. */
function useInstall() {
  const { confirm } = useTalk()
  const [busy, setBusy] = useState(false)

  async function install({ latest, page, installs }: Update) {
    const shell = window.pywebview?.api
    if (!shell?.update || !installs) {
      if (page) window.open(page, '_blank', 'noopener')
      return ''
    }
    const yes = await confirm({ title: `Update to ${latest}?`, note: 'Socks closes, and opens again when it is done.', action: 'Update', safe: true })
    if (!yes) return ''
    setBusy(true)
    const problem = await shell.update().catch(() => "Couldn't update. Try again.")
    if (problem) setBusy(false)
    return problem
  }
  return { install, busy }
}

/** Shown only when a newer Socks is out. */
export function UpdateButton() {
  const { data, reload } = useData<Update>('/api/update')
  const { install, busy } = useInstall()
  const { say } = useTalk()
  useEffect(() => {
    window.addEventListener(CHECKED, reload)
    return () => window.removeEventListener(CHECKED, reload)
  }, [reload])
  if (!data?.latest) return null
  return (
    <button type="button" className="update" disabled={busy} onClick={async () => {
      const problem = await install(data)
      if (problem) say(problem, true)
    }}>
      {busy ? 'updating…' : 'update'}
    </button>
  )
}

/** The gear: this version and its updates, then how the PDF prints the pay period. */
export function SettingsButton() {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" className="round" aria-label="Settings" onClick={() => setOpen(true)}>
        <Icon name="gear" />
      </button>
      {open && (
        <Dialog title="Settings" onClose={() => setOpen(false)}>
          <VersionCheck />
          <PeriodOnPdf />
          <div className="actions">
            <button className="btn" type="button" onClick={() => setOpen(false)}>Done</button>
          </div>
        </Dialog>
      )}
    </>
  )
}

function VersionCheck() {
  const { data } = useData<Update>('/api/update')
  const [checked, setChecked] = useState<Update | null>(null)
  const [checking, setChecking] = useState(false)
  const [problem, setProblem] = useState('')
  const { install, busy } = useInstall()
  const shown = checked ?? data

  async function check() {
    setChecking(true)
    try {
      const answer = await post<Update>('/api/update/check', {})
      setChecked(answer)
      window.dispatchEvent(new Event(CHECKED))
    } catch {
      setChecked({ ...(shown ?? { current: '', latest: null, page: null, installs: false, released: null, notes: [] }), reached: false })
    } finally {
      setChecking(false)
    }
  }

  // Opened before GitHub was asked: ask now, so a new release shows without a click.
  const unknown = data !== undefined && data.released === null
  useEffect(() => {
    if (unknown) void check()
  }, [unknown])

  const newer = shown?.latest ?? null
  return (
    <>
      <div className="version">
        <div>
          <p>Version <b>{shown?.current ?? '…'}</b></p>
          <div role="status">
            {newer && <p className="version-new">{newer} is out</p>}
            {checked?.reached && !newer && <p className="up-to-date"><Icon name="check" />Up to date</p>}
            {checked && !checked.reached && <p className="wrong">Couldn't reach GitHub.</p>}
          </div>
        </div>
        {newer && shown ? (
          <button className="btn go" type="button" disabled={busy} onClick={async () => { setProblem(''); setProblem(await install(shown)) }}>
            {busy ? 'Updating…' : `Update to ${newer}`}
          </button>
        ) : (
          <button className="btn go" type="button" disabled={checking} onClick={check}>
            {checking ? 'Checking…' : 'Check for updates'}
          </button>
        )}
      </div>
      {/* Here and not as a message, which this box would cover. */}
      {problem && <p className="alert" role="alert">{problem}</p>}

      {newer && shown && shown.notes.length > 0 && (
        <section className="news">
          <h3>What's new in {newer}</h3>
          <ul>{shown.notes.map((line) => <li key={line}>{line}</li>)}</ul>
        </section>
      )}
    </>
  )
}

/** Saved as soon as one is picked. */
function PeriodOnPdf() {
  const { data, error } = useData<Settings>('/api/settings')
  const [picked, setPicked] = useState<boolean | null>(null)
  const [saving, setSaving] = useState(false)
  const [problem, setProblem] = useState('')
  const dates = picked ?? data?.periodDates

  async function pick(next: boolean) {
    const before = dates ?? null
    setPicked(next)
    setProblem('')
    setSaving(true)
    try {
      await post('/api/settings', { periodDates: next })
    } catch (refused) {
      setPicked(before)
      setProblem(refused instanceof ApiError ? refused.message : "Couldn't save that.")
    } finally {
      setSaving(false)
    }
  }

  const trouble = problem || error?.message
  return (
    <fieldset className="print-as">
      <legend>Pay period on the PDF</legend>
      {data && ([[true, 'Number and dates', data.samples.dates], [false, 'Number only', data.samples.number]] as const).map(([value, label, sample]) => (
        <label key={label}>
          <span className="print-name">
            <input type="radio" name="print-as" checked={dates === value} disabled={saving} onChange={() => pick(value)} />
            {label}
          </span>
          <span className="print-sample"><b>PAYROLL PERIOD:</b><span>{sample}</span></span>
        </label>
      ))}
      {trouble && <p className="alert" role="alert">{trouble}</p>}
    </fieldset>
  )
}
