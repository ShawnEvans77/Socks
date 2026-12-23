import { useEffect, useRef, useState, type MouseEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { useData, type Home } from '../api'
import { Orbit, useOrbitSpeed } from '../Orbit'
import { Sock } from '../Sock'

/** A sock pulled out wide: a curved band with a cuff at both ends. A longer label pulls it longer. */
export function Band({ label, length = 440 }: { label: string; length?: number }) {
  const ends = [36, length - 36]
  // The stripes stay beside the cuffs however long the band is, and the label gets the middle.
  const near = 11 * 440 / length
  const stripes = `0 ${near} 2 3 2 ${100 - 2 * (near + 7)} 2 3 2 ${near}`
  return (
    <svg viewBox={`0 0 ${length} 124`} aria-hidden="true">
      <defs><path id="band" d={`M34 40Q${length / 2} 92 ${length - 34} 40`} pathLength="100" /></defs>
      <g className="band-edge" transform="translate(0 8)">
        <use href="#band" />
        {ends.map((x, n) => <Cuff key={x} x={x} turn={n ? -16 : 16} />)}
      </g>
      <g className="band-face">
        <use href="#band" />
        <use className="band-stripes" href="#band" strokeDasharray={stripes} />
        {ends.map((x, n) => <Cuff key={x} x={x} turn={n ? -16 : 16} />)}
        <text dy="13"><textPath href="#band" startOffset="50%">{label}</textPath></text>
      </g>
    </svg>
  )
}

function Cuff({ x, turn }: { x: number; turn: number }) {
  return (
    <g className="band-cuff" transform={`translate(${x} 41) rotate(${turn})`}>
      <rect x="-24" y="-39" width="48" height="78" rx="13" />
      <path d="M-11-22h22M-11-7.500h22M-11 7.500h22M-11 22h22" />
    </g>
  )
}

export function LandingPage() {
  const { data, error } = useData<Home>('/api/home')
  const [orbit, spin] = useOrbitSpeed()
  const navigate = useNavigate()
  const [leaving, setLeaving] = useState(false)
  const gone = useRef(false)
  const timer = useRef(0)
  // Going somewhere else first calls off the trip to start.
  useEffect(() => () => clearTimeout(timer.current), [])
  const period = data?.period
  const speed = (to: number) => () => gone.current || spin(to)

  // With nobody added yet, start flies through the rings into the welcome.
  function start(event: MouseEvent) {
    if (!data || data.employees.length || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    event.preventDefault()
    if (gone.current) return
    gone.current = true
    setLeaving(true)
    spin(16)
    timer.current = window.setTimeout(() => navigate('/start'), 640)
  }

  return (
    <div className={`landing${leaving ? ' is-leaving' : ''}`}>
      <title>Socks</title>
      <div className="logo">
        <Orbit ref={orbit} start={period?.start} />
        {/* Behind the word, so the edge around the c shows against it. */}
        <Sock name="thick" className="logo-sock" />
        <h1>socks</h1>
      </div>
      <p className="landing-period">
        {period
          ? <><strong>pay period: {period.number}</strong><span>{period.range}</span></>
          : data && !error && <span>no pay period today</span>}
      </p>
      <Link
        className="band" to="/start" aria-label="start" onClick={start}
        onPointerEnter={speed(6)} onPointerLeave={speed(1)} onFocus={speed(6)} onBlur={speed(1)}
      >
        <Band label="start" />
      </Link>
    </div>
  )
}
