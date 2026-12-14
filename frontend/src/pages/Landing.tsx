import { Link } from 'react-router'
import { useData, type Home } from '../api'
import { Orbit, useOrbitSpeed } from '../Orbit'
import { Sock } from '../Sock'

/** A sock pulled out wide: a curved band with a cuff at both ends. */
function StartBand() {
  return (
    <svg viewBox="0 0 440 124" aria-hidden="true">
      <defs><path id="band" d="M34 40Q220 92 406 40" pathLength="100" /></defs>
      <g className="band-edge" transform="translate(0 8)">
        <use href="#band" />
        {[16, -16].map((turn) => <Cuff key={turn} turn={turn} />)}
      </g>
      <g className="band-face">
        <use href="#band" />
        <use className="band-stripes" href="#band" />
        {[16, -16].map((turn) => <Cuff key={turn} turn={turn} />)}
        <text dy="13"><textPath href="#band" startOffset="50%">start</textPath></text>
      </g>
    </svg>
  )
}

function Cuff({ turn }: { turn: number }) {
  return (
    <g className="band-cuff" transform={`translate(${turn > 0 ? 36 : 404} 41) rotate(${turn})`}>
      <rect x="-24" y="-39" width="48" height="78" rx="13" />
      <path d="M-11-22h22M-11-7.500h22M-11 7.500h22M-11 22h22" />
    </g>
  )
}

export function LandingPage() {
  const { data, error } = useData<Home>('/api/home')
  const [orbit, spin] = useOrbitSpeed()
  const period = data?.period
  return (
    <div className="landing">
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
        className="band" to="/start" aria-label="start"
        onPointerEnter={() => spin(6)} onPointerLeave={() => spin(1)} onFocus={() => spin(6)} onBlur={() => spin(1)}
      >
        <StartBand />
      </Link>
    </div>
  )
}
