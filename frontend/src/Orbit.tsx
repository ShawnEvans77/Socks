import { useRef, type CSSProperties, type ReactNode, type Ref } from 'react'
import { fromIso } from './api'

// Long socks chasing each other around the logo. Every ring is its own element and
// only ever turns, so the browser moves it without drawing anything again.

/** A point on a circle. 0 degrees is the top, and it goes clockwise. */
export const at = (radius: number, degrees: number) => {
  const angle = (degrees - 90) * Math.PI / 180
  return `${(radius * Math.cos(angle)).toFixed(2)} ${(radius * Math.sin(angle)).toFixed(2)}`
}

export const arc = (radius: number, from: number, to: number) =>
  `M${at(radius, from)}A${radius} ${radius} 0 ${to - from > 180 ? 1 : 0} 1 ${at(radius, to)}`

interface LongSockProps {
  radius: number
  width: number
  /** How much of the circle it covers, in degrees. */
  length: number
  knit: string
  trim: string
}

/** It starts at the top with its cuff and ends at the toe. */
export function LongSock({ radius, width, length, knit, trim }: LongSockProps) {
  const turn = (distance: number) => distance / radius * 180 / Math.PI
  const heel = length - turn(width * 0.55)
  const cuff = width * 0.66
  return (
    <g fill="none" strokeWidth={width}>
      <path className="gap" d={arc(radius, 0, length)} strokeWidth={width + 14} strokeLinecap="round" />
      <path d={arc(radius, heel, length)} stroke={trim} strokeLinecap="round" />
      <path d={arc(radius, 0, heel)} stroke={knit} />
      {[1.05, 1.55, 2.05].map((place) => (
        <path key={place} d={arc(radius, turn(width * place), turn(width * (place + 0.24)))} stroke={trim} />
      ))}
      <g transform={`translate(0 ${-radius})`}>
        <rect className="gap" x={-cuff / 2 - 7} y={-width * 0.62 - 7} width={cuff + 14} height={width * 1.24 + 14} rx={width * 0.2 + 7} />
        <rect x={-cuff / 2} y={-width * 0.62} width={cuff} height={width * 1.24} rx={width * 0.22} fill={trim} />
        <path
          d={[-0.36, -0.12, 0.12, 0.36].map((y) => `M${-cuff * 0.24} ${y * width}h${cuff * 0.48}`).join('')}
          stroke={knit} strokeWidth={width * 0.06} strokeLinecap="round" opacity="0.5"
        />
      </g>
    </g>
  )
}

interface RingProps {
  /** Seconds for one turn. */
  turn: number
  /** Where it starts, in degrees. */
  from: number
  left?: boolean
  /** How far its circle sits from the middle, so the rings run into each other. */
  off?: number
  order: number
  children: ReactNode
}

// A ring that turns left is the same ring in a mirror, so the toe always goes first.
export function Ring({ turn, from, left, off = 0, order, children }: RingProps) {
  return (
    <div className={`ring${left ? ' is-left' : ''}`} style={{ '--order': order } as CSSProperties}>
      <div className="ring-turn" style={{ animationDuration: `${turn}s` }}>
        <svg viewBox="-300 -300 600 600">
          <g transform={`rotate(${from}) translate(${off} 0)`}>{children}</g>
        </svg>
      </div>
    </div>
  )
}

/** One stitch for each day of the pay period: done, today, still to come. */
function Days({ start }: { start?: string }) {
  const today = start ? Math.round((new Date().setHours(0, 0, 0, 0) - fromIso(start).getTime()) / 86_400_000) : -1
  return (
    <g className="ring-days" fill="none" strokeWidth="10" strokeLinecap="round">
      {Array.from({ length: 14 }, (_, day) => (
        <path key={day} d={arc(284, day * 360 / 14 + 4, (day + 1) * 360 / 14 - 4)} className={day < today ? 'is-done' : day === today ? 'is-today' : ''} />
      ))}
    </g>
  )
}

export function Orbit({ start, ref }: { start?: string; ref: Ref<HTMLDivElement> }) {
  return (
    <div className="orbit" aria-hidden="true" ref={ref}>
      <Ring turn={200} from={200} order={4}>
        <LongSock radius={560} width={84} length={120} knit="var(--far)" trim="var(--far-trim)" />
        <g transform="rotate(180)"><LongSock radius={560} width={84} length={100} knit="var(--far)" trim="var(--far-trim)" /></g>
      </Ring>
      <Ring turn={160} from={16} order={4} left><Days start={start} /></Ring>
      <Ring turn={74} from={-26} off={5} order={3}>
        <LongSock radius={238} width={42} length={158} knit="var(--maroon)" trim="var(--gold)" />
        <path className="thread" d={arc(238, 196, 262)} stroke="var(--maroon)" />
      </Ring>
      <Ring turn={58} from={28} off={12} order={1}>
        <LongSock radius={178} width={26} length={170} knit="var(--rose)" trim="var(--maroon)" />
        <path className="thread" d={arc(178, 220, 300)} stroke="var(--gold)" />
      </Ring>
      <Ring turn={46} from={190} off={14} order={2} left>
        <LongSock radius={212} width={34} length={112} knit="var(--gold)" trim="var(--maroon)" />
      </Ring>
    </div>
  )
}

/** Change how fast the rings turn, easing there over about half a second. */
export function useOrbitSpeed() {
  const ref = useRef<HTMLDivElement>(null)
  const speed = useRef({ now: 1, frame: 0 })
  function go(to: number) {
    const { current } = speed
    cancelAnimationFrame(current.frame)
    const turns = [...ref.current?.querySelectorAll('.ring-turn') ?? []].flatMap((ring) => ring.getAnimations())
    const from = current.now
    const began = performance.now()
    current.frame = requestAnimationFrame(function step(time) {
      const t = Math.min(1, Math.max(0, (time - began) / 650))
      current.now = from + (to - from) * (1 - (1 - t) ** 3)
      for (const turn of turns) turn.updatePlaybackRate(current.now)
      if (t < 1) current.frame = requestAnimationFrame(step)
    })
  }
  return [ref, go] as const
}
