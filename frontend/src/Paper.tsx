import { preload } from 'react-dom'
import type { Mark } from './api'
import blank from './blank-timesheet.webp'

// The template is one US Letter page, 612 by 792 points.
const WIDTH = 612
const HEIGHT = 792

/** Fetch the blank form before it is needed, so the paper never arrives empty. */
export const preloadPaper = () => preload(blank, { as: 'image' })

/** The finished timesheet: a picture of the blank form, with the same marks the PDF has.
 * A browser's own PDF viewer flashes black or grey while it starts, and each one looks different. */
export function Paper({ marks }: { marks: Mark[] }) {
  return (
    <div className="paper">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label="Preview of the PDF">
        <image href={blank} width={WIDTH} height={HEIGHT} />
        {marks.map((mark, n) => {
          switch (mark.kind) {
            case 'text':
              return <text key={n} x={mark.x} y={HEIGHT - mark.y} fontSize={mark.size} fontWeight={mark.bold ? 700 : 400} textAnchor={mark.anchor}>{mark.text}</text>
            case 'line':
              return <line key={n} x1={mark.x1} y1={HEIGHT - mark.y1} x2={mark.x2} y2={HEIGHT - mark.y2} strokeWidth={mark.width} />
            case 'clear':
              return <rect key={n} x={mark.x} y={HEIGHT - mark.y - mark.height} width={mark.width} height={mark.height} />
          }
        })}
      </svg>
    </div>
  )
}
