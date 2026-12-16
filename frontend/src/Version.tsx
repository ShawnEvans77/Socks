import { useEffect, useState } from 'react'
import { post, useData, type Update } from './api'
import { Dialog, Icon, useTalk } from './ui'

declare global {
  /** Only in the desktop window (desktop/window.py, Shell). */
  interface Window { pywebview?: { api?: { update?: () => Promise<string> } } }
}

// A check from the version panel tells the header's update button to look again.
const CHECKED = 'socks update checked'

/** Install a newer Socks. In the window it installs; in a browser it opens the release. */
function useInstall() {
  const { confirm, say } = useTalk()
  const [busy, setBusy] = useState(false)

  async function install(latest: string, page: string | null) {
    const shell = window.pywebview?.api
    if (!shell?.update) {
      if (page) window.open(page, '_blank', 'noopener')
      return
    }
    const yes = await confirm({ title: `Update to ${latest}?`, note: 'Socks closes, and opens again when it is done.', action: 'Update', safe: true })
    if (!yes) return
    setBusy(true)
    const problem = await shell.update().catch(() => "Couldn't update. Try again.")
    if (problem) {
      setBusy(false)
      say(problem, true)
    }
  }
  return { install, busy }
}

/** Shown only when a newer Socks is out. */
export function UpdateButton() {
  const { data, reload } = useData<Update>('/api/update')
  const { install, busy } = useInstall()
  useEffect(() => {
    window.addEventListener(CHECKED, reload)
    return () => window.removeEventListener(CHECKED, reload)
  }, [reload])
  if (!data?.latest) return null
  const { latest, page } = data
  return (
    <button type="button" className="update" disabled={busy} onClick={() => install(latest, page)}>
      {busy ? 'updating…' : 'update'}
    </button>
  )
}

/** The gear: this version, the latest release and what it brought, and a way to check again. */
export function VersionButton() {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" className="round" aria-label="Version and updates" onClick={() => setOpen(true)}>
        <Icon name="gear" />
      </button>
      {open && <VersionPanel onClose={() => setOpen(false)} />}
    </>
  )
}

function VersionPanel({ onClose }: { onClose: () => void }) {
  const { data } = useData<Update>('/api/update')
  const [checked, setChecked] = useState<Update | null>(null)
  const [checking, setChecking] = useState(false)
  const { install, busy } = useInstall()
  const shown = checked ?? data

  async function check() {
    setChecking(true)
    try {
      const answer = await post<Update>('/api/update/check', {})
      setChecked(answer)
      window.dispatchEvent(new Event(CHECKED))
    } catch {
      setChecked({ ...(shown ?? { current: '', latest: null, page: null, released: null, notes: [] }), reached: false })
    } finally {
      setChecking(false)
    }
  }

  // Opened before GitHub was asked: ask now, so the latest release shows without a click.
  const unknown = data !== undefined && data.released === null
  useEffect(() => {
    if (unknown) void check()
  }, [unknown])

  const newer = shown?.latest ?? null
  return (
    <Dialog title="Socks" onClose={onClose}>
      <dl className="versions">
        <div><dt>This version</dt><dd>{shown?.current ?? '…'}</dd></div>
        <div className={newer ? 'is-new' : ''}>
          <dt>Latest release</dt>
          <dd>{shown?.released ?? (checking || !shown ? '…' : 'Unknown')}</dd>
        </div>
      </dl>

      {shown?.released && shown.notes.length > 0 && (
        <section className="news">
          <h3>What's new in {shown.released}</h3>
          <ul>{shown.notes.map((line) => <li key={line}>{line}</li>)}</ul>
        </section>
      )}

      {checked && !checked.reached && <p className="alert" role="alert">Couldn't reach GitHub.</p>}
      {checked?.reached && !newer && <p className="up-to-date" role="status"><Icon name="check" />Up to date</p>}

      <div className="actions">
        <button className="link" type="button" onClick={onClose}>Close</button>
        <button className={`btn${newer ? '' : ' go'}`} type="button" disabled={checking || busy} onClick={check}>
          {checking ? 'Checking…' : 'Check for updates'}
        </button>
        {newer && (
          <button className="btn go" type="button" disabled={busy} onClick={() => install(newer, shown?.page ?? null)}>
            {busy ? 'Updating…' : `Update to ${newer}`}
          </button>
        )}
      </div>
    </Dialog>
  )
}
