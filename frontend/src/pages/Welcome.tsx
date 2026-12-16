import type { CSSProperties } from 'react'
import { Link } from 'react-router'
import { arc, LongSock, Ring, useOrbitSpeed } from '../Orbit'
import { EmptySock, Sock } from '../Sock'
import { Band } from './Landing'

// What a new copy of Socks opens to after start: the landing's rings, a step further
// in. A wheel goes round the words carrying socks, one seat still empty for the first
// person added, and little long socks in the gaps between them.

/** Which yarn and pattern each seat's sock has. The first seat is the empty one. */
const SOCKS = [[0, 0], [6, 1], [3, 2], [1, 3], [4, 1]] as const
const SEATS = SOCKS.length + 1
const RIM = 282

/** Little long socks, each in the gap after a seat, so they never meet the socks. */
const RUNNERS = [
  { after: 0, length: 20, knit: 'var(--rose)', trim: 'var(--maroon)' },
  { after: 2, length: 24, knit: 'var(--gold)', trim: 'var(--maroon)' },
  { after: 4, length: 22, knit: 'var(--maroon)', trim: 'var(--gold)' },
]

const seatAt = (seat: number) => seat * 360 / SEATS - 20

// Everything on the wheel turns with it, so each sock faces the way it goes:
// leg out, toe first, like the long socks.
function Wheel() {
  return (
    <div className="ring wheel" style={{ '--order': 3 } as CSSProperties}>
      <div className="ring-turn" style={{ animationDuration: '84s' }}>
        <svg viewBox="-300 -300 600 600">
          {RUNNERS.map(({ after, length, knit, trim }) => (
            <g key={after} transform={`rotate(${seatAt(after) + 180 / SEATS - length / 2})`}>
              <LongSock radius={RIM} width={13} length={length} knit={knit} trim={trim} />
            </g>
          ))}
        </svg>
        {Array.from({ length: SEATS }, (_, seat) => {
          const sock = SOCKS[seat - 1]
          return (
            <span
              key={seat} className={`seat${sock ? '' : ' is-empty'}`}
              style={{ '--at': `${seatAt(seat)}deg`, '--seat': seat } as CSSProperties}
            >
              <span className="swing">{sock ? <Sock name="" yarn={sock[0]} pattern={sock[1]} /> : <EmptySock />}</span>
            </span>
          )
        })}
      </div>
    </div>
  )
}

export function Welcome() {
  const [orbit, spin] = useOrbitSpeed()
  return (
    <div className="welcome">
      <title>Welcome - Socks</title>
      <div className="welcome-orbit" aria-hidden="true" ref={orbit}>
        <Ring turn={210} from={110} order={4} left>
          <LongSock radius={372} width={70} length={130} knit="var(--far)" trim="var(--far-trim)" />
          <g transform="rotate(190)"><LongSock radius={372} width={70} length={90} knit="var(--far)" trim="var(--far-trim)" /></g>
        </Ring>
        <Ring turn={62} from={-34} order={1}>
          <LongSock radius={204} width={18} length={150} knit="var(--rose)" trim="var(--maroon)" />
          <path className="thread" d={arc(204, 196, 300)} stroke="var(--gold)" />
        </Ring>
        <Ring turn={44} from={140} order={2} left>
          <LongSock radius={234} width={26} length={116} knit="var(--gold)" trim="var(--maroon)" />
          <path className="thread" d={arc(234, 150, 216)} stroke="var(--maroon)" />
        </Ring>
        <Wheel />
      </div>
      <div className="welcome-words">
        <h1>welcome<br />to socks</h1>
        <p>Add an employee to get started.</p>
        <Link
          className="band" to="/employees/new?then=start" aria-label="add employee"
          onPointerEnter={() => spin(5)} onPointerLeave={() => spin(1)} onFocus={() => spin(5)} onBlur={() => spin(1)}
        >
          <Band label="add employee" length={560} />
        </Link>
      </div>
    </div>
  )
}
