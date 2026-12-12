import '@fontsource-variable/bricolage-grotesque/wght.css'
import '@fontsource-variable/figtree/wght.css'
import './styles.css'
import { StrictMode, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation } from 'react-router'
import { ApiError } from './api'
import { Sock } from './Sock'
import { Icon, TalkProvider, Trouble } from './ui'
import { DaysOffPage } from './pages/DaysOff'
import { EmployeePage } from './pages/Employee'
import { EmployeesPage } from './pages/Employees'
import { HomePage } from './pages/Home'
import { PayPeriodsPage } from './pages/PayPeriods'
import { ResultPage } from './pages/Result'
import { TimesheetPage } from './pages/Timesheet'

// index.html sets the saved theme before the first paint.
function ThemeButton() {
  const system = matchMedia('(prefers-color-scheme: dark)')
  const [theme, setTheme] = useState(document.documentElement.dataset.theme ?? (system.matches ? 'dark' : 'light'))
  const other = theme === 'dark' ? 'light' : 'dark'
  return (
    <button
      type="button" className="round" aria-label={`Use the ${other} theme`}
      onClick={() => {
        document.documentElement.dataset.theme = other
        localStorage.setItem('socks theme', other)
        setTheme(other)
      }}
    >
      <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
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
        <Link className="brand" to="/"><Sock name="thick" size={40} />Socks</Link>
        <nav aria-label="Main">
          <NavLink to="/" className={pathname === '/' || pathname.startsWith('/timesheet') ? 'active' : ''}>Timesheets</NavLink>
          <NavLink to="/employees">Employees</NavLink>
          <NavLink to="/pay-periods">Pay periods</NavLink>
          <NavLink to="/days-off">Days off</NavLink>
        </nav>
        <ThemeButton />
      </div></header>
      <main id="main" tabIndex={-1}>
        <Routes>
          <Route path="/" element={<HomePage />} />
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
