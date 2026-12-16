import { useId, type CSSProperties } from 'react'

// Everyone gets a sock. The same name always gives the same one.

/** A pale yarn, which is a little softer in the dark. */
const pale = (color: string) => `light-dark(${color}, color-mix(in oklab, ${color} 94%, #341926))`

const YARNS = [
  { knit: 'var(--wool-wine)', trim: 'var(--wool-gold)', mark: pale('#fbe3ea') },
  { knit: 'var(--wool-gold)', trim: 'var(--wool-wine)', mark: pale('#fff6df') },
  { knit: 'var(--wool-rose)', trim: 'var(--wool-plum)', mark: pale('#fff1f4') },
  { knit: 'var(--wool-pine)', trim: pale('#f6c9a8'), mark: pale('#e3f2ea') },
  { knit: 'var(--wool-violet)', trim: pale('#f0a6b8'), mark: pale('#efe6f8') },
  { knit: 'var(--wool-rust)', trim: 'var(--wool-bark)', mark: pale('#ffe9d6') },
  { knit: 'var(--wool-sky)', trim: pale('#f7e2b0'), mark: pale('#e8f3fb') },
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

interface SockProps {
  name: string
  size?: number
  className?: string
  /** Pick the yarn and pattern instead of taking them from the name. */
  yarn?: number
  pattern?: number
}

export function Sock({ name, size = 64, className = '', yarn: pickedYarn, pattern: pickedPattern }: SockProps) {
  const id = useId()
  const seed = hash(name || 'socks')
  const yarn = YARNS[(pickedYarn ?? seed) % YARNS.length]!
  const pattern = PATTERNS[(pickedPattern ?? seed >>> 4) % PATTERNS.length]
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

/** The sock of someone not added yet: only its outline, with a plus where the pattern goes. */
export function EmptySock({ size = 64 }: { size?: number }) {
  return (
    <svg className="sock empty-sock" width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      <path className="empty-sock-shape" d={SHAPE} />
      <rect className="empty-sock-cuff" x="14.5" y="3" width="27" height="10" rx="4" />
      <path className="empty-sock-plus" d="M28 26v14M21 33h14" />
    </svg>
  )
}

/** Socks hanging from the header, each on a string of its own length. */
export function HangingSocks({ names, size }: { names: string[]; size: number }) {
  return (
    <div className="hanging" aria-hidden="true">
      {names.map((name, n) => (
        <span key={`${name} ${n}`} style={{ '--drop': `${[22, 58, 34][n % 3]}px`, animationDelay: `${-n * 1.3}s` } as CSSProperties}>
          <i /><Sock name={name} size={size} />
        </span>
      ))}
    </div>
  )
}
