import '@fontsource-variable/bricolage-grotesque/wght.css'
import '@fontsource-variable/figtree/wght.css'
import './styles.css'
import { StrictMode, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation } from 'react-router'
import { ApiError, useData, type Update } from './api'
import { Sock } from './Sock'
import { Icon, TalkProvider, Trouble, useTalk } from './ui'
import { DaysOffPage } from './pages/DaysOff'
import { EmployeePage } from './pages/Employee'
import { EmployeesPage } from './pages/Employees'
import { LandingPage } from './pages/Landing'
import { PayPeriodsPage } from './pages/PayPeriods'
import { ResultPage } from './pages/Result'
import { StartPage } from './pages/Start'
import { TimesheetPage } from './pages/Timesheet'
import { TimesheetsPage } from './pages/Timesheets'

// index.html sets the saved theme before the first paint.
function ThemeButton() {
  const system = matchMedia('(prefers-color-scheme: dark)')
  const [theme, setTheme] = useState(document.documentElement.dataset.theme ?? (system.matches ? 'dark' : 'light'))
  const other = theme === 'dark' ? 'light' : 'dark'
  function change() {
    document.documentElement.dataset.theme = other
    localStorage.setItem('socks theme', other)
    flushSync(() => setTheme(other))
  }
  return (
    <button
      type="button" className="round" aria-label={`Use the ${other} theme`}
      onClick={() => {
        // The new side rolls down over the old one (movement.css).
        const still = matchMedia('(prefers-reduced-motion: reduce)').matches
        if (still || !document.startViewTransition) change()
        else document.startViewTransition(change).ready.catch(() => {})
      }}
    >
      <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
    </button>
  )
}

declare global {
  /** Only in the desktop window (desktop/window.py, Shell). */
  interface Window { pywebview?: { api?: { update?: () => Promise<string> } } }
}

/** Shown only when a newer Socks is out. In the window it installs; in a browser it opens the release. */
function UpdateButton() {
  const { data } = useData<Update>('/api/update')
  const { confirm, say } = useTalk()
  const [busy, setBusy] = useState(false)
  if (!data?.latest) return null
  const { latest, page } = data

  async function update() {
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

  return (
    <button type="button" className="update" disabled={busy} onClick={update}>
      {busy ? 'updating…' : 'update'}
    </button>
  )
}

/** Start each new page or question at the top, with its heading read out. */
function useFreshStart() {
  const { pathname, search } = useLocation()
  const first = useRef(true)
  useEffect(() => {
    if (first.current) { first.current = false; return }
    window.scrollTo(0, 0)
  }, [pathname, search])
}

function App() {
  useFreshStart()
  const { pathname } = useLocation()
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="top"><div className="top-in">
        <Link className="brand" to="/"><Sock name="thick" size={40} />socks</Link>
        <nav aria-label="Main">
          <NavLink to="/timesheets" className={/^\/(start|timesheet)/.test(pathname) ? 'active' : ''}>timesheets</NavLink>
          <NavLink to="/employees">employees</NavLink>
          <NavLink to="/pay-periods">pay periods</NavLink>
          <NavLink to="/days-off">days off</NavLink>
        </nav>
        <UpdateButton />
        <ThemeButton />
      </div></header>
      <main id="main" tabIndex={-1}>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/start" element={<StartPage />} />
          <Route path="/timesheets" element={<TimesheetsPage />} />
          <Route path="/timesheet" element={<TimesheetPage />} />
          <Route path="/timesheet/done" element={<ResultPage />} />
          <Route path="/employees" element={<EmployeesPage />} />
          <Route path="/employees/new" element={<EmployeePage key="new" />} />
          <Route path="/employees/edit" element={<EmployeePage key="edit" />} />
          <Route path="/pay-periods" element={<PayPeriodsPage />} />
          <Route path="/days-off" element={<DaysOffPage />} />
          <Route path="*" element={<Trouble error={new ApiError(404, { error: "There's nothing at this address." })} />} />
        </Routes>
      </main>
    </>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <TalkProvider>
        <App />
      </TalkProvider>
    </BrowserRouter>
  </StrictMode>,
)
