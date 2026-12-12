import { useId, type CSSProperties } from 'react'

// Everyone gets a sock. The same name always gives the same one.

const YARNS = [
  { knit: '#8a1f42', trim: '#f3b63a', mark: '#fbe3ea' },
  { knit: '#f3b63a', trim: '#8a1f42', mark: '#fff6df' },
  { knit: '#e99ab0', trim: '#6d1734', mark: '#fff1f4' },
  { knit: '#2f6f62', trim: '#f6c9a8', mark: '#e3f2ea' },
  { knit: '#54406e', trim: '#f0a6b8', mark: '#efe6f8' },
  { knit: '#d9603b', trim: '#4a1b2c', mark: '#ffe9d6' },
  { knit: '#4d7fa8', trim: '#f7e2b0', mark: '#e8f3fb' },
]

const PATTERNS = [
  // Stripes
  <g key="stripes">{[16, 26, 36, 46, 56].map((y) => <path key={y} d={`M0 ${y}h64v5H0z`} />)}</g>,
  // Dots
  <g key="dots">
    {[18, 28, 38, 48, 58].flatMap((y, row) =>
      [14, 24, 34, 44, 54].map((x) => <circle key={`${x} ${y}`} cx={x + (row % 2) * 5} cy={y} r="2.1" />))}
  </g>,
  // Argyle
  <g key="argyle">
    {[21, 37, 53].flatMap((y) => [27, 43].map((x) => <path key={`${x} ${y}`} d={`M${x} ${y - 8}l6 8-6 8-6-8z`} />))}
  </g>,
  // Zigzag
  <g key="zigzag" fill="none" strokeWidth="3" strokeLinejoin="round">
    {[20, 30, 40, 50].map((y) => <path key={y} d={`M4 ${y}l6-5 6 5 6-5 6 5 6-5 6 5 6-5 6 5 6-5`} />)}
  </g>,
]

function hash(text: string) {
  let sum = 7
  for (const letter of text.trim().toLowerCase()) sum = (sum * 31 + letter.charCodeAt(0)) >>> 0
  return sum
}

const SHAPE = 'M17 6h22v24.5c0 3.4 1.6 5.6 4.6 7.1l7.6 3.9c8.6 4.4 6.2 17.5-4 17.5H37C25 59 17 51.5 17 40z'

export function Sock({ name, size = 64, className = '' }: { name: string; size?: number; className?: string }) {
  const id = useId()
  const seed = hash(name || 'socks')
  const yarn = YARNS[seed % YARNS.length]!
  const pattern = PATTERNS[(seed >>> 4) % PATTERNS.length]
  return (
    <svg className={`sock ${className}`} width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      <clipPath id={id}><path d={SHAPE} /></clipPath>
      <path d={SHAPE} fill={yarn.knit} />
      <g clipPath={`url(#${id})`}>
        <g fill={yarn.mark} stroke={yarn.mark} strokeWidth="0" opacity="0.9">{pattern}</g>
        <circle cx="18" cy="52" r="12.5" fill={yarn.trim} />
        <circle cx="57" cy="52" r="11.5" fill={yarn.trim} />
      </g>
      <rect x="14.5" y="3" width="27" height="10" rx="4" fill={yarn.trim} />
      <path d="M20 5.5v5M25 5.5v5M30.5 5.5v5M36 5.5v5" stroke={yarn.knit} strokeWidth="1.4" strokeLinecap="round" opacity="0.45" />
    </svg>
  )
}

const BULBS = ['#f2b233', '#e0567f', '#3f9b7c', '#f7e2b0']
/** How far down the rope hangs at x, from 0 to 1. */
const drop = (x: number) => 6 + 4 * x * (1 - x) * 30

/** A washing line with everyone's socks on it. */
export function ClothesLine({ names }: { names: string[] }) {
  const spare = ['holiday', 'sunday', 'thick', 'gym', 'odd one', 'lucky', 'left']
  const socks = [...names, ...spare].slice(0, Math.max(7, Math.min(names.length, 9)))
  return (
    <div className="line" aria-hidden="true">
      <svg className="line-rope" viewBox="0 0 100 20" preserveAspectRatio="none">
        <path d="M0 2Q50 22 100 2" vectorEffect="non-scaling-stroke" />
      </svg>
      {new Date().getMonth() === 11 && socks.slice(1).map((_, n) => {
        const x = (n + 1) / socks.length
        return <b key={n} className="bulb" style={{ left: `${x * 100}%`, top: `${drop(x)}px`, '--c': BULBS[n % BULBS.length], animationDelay: `${-n * 0.9}s` } as CSSProperties} />
      })}
      {socks.map((name, n) => {
        const x = (n + 0.5) / socks.length
        return (
          <span key={`${name} ${n}`} className="line-sock" style={{ left: `${x * 100}%`, top: `${drop(x)}px`, animationDelay: `${-n * 0.7}s` }}>
            <i />
            <Sock name={name} size={84} />
          </span>
        )
      })}
    </div>
  )
}
