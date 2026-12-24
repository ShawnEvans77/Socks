import {
  createContext, useContext, useEffect, useId, useRef, useState, type ReactNode,
} from 'react'
import { Link } from 'react-router'
import { post, type ApiError } from './api'
import { HangingSock } from './Sock'

// ── Icons ──

const ICONS = {
  arrow: 'M5 12h14M13 6l6 6-6 6',
  back: 'M19 12H5M11 6l-6 6 6 6',
  plus: 'M12 5v14M5 12h14',
  close: 'M6 6l12 12M18 6L6 18',
  check: 'M5 12.500l4.5 4.500L19 7.5',
  download: 'M12 4v11M7 10.500l5 5 5-5M5 20h14',
  sun: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2.500v2M12 19.500v2M2.5 12h2M19.5 12h2M5.3 5.300l1.4 1.400M17.3 17.300l1.4 1.400M5.3 18.700l1.4-1.400M17.3 6.700l1.4-1.4',
  moon: 'M20 14.500A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.500z',
  left: 'M15 6l-6 6 6 6',
  right: 'M9 6l6 6-6 6',
  gear: 'M12 8.500a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM10.3 2.500h3.4l.5 2.600 1.900 1.100 2.500-.9 1.700 2.900-2 1.700v2.200l2 1.700-1.700 2.900-2.500-.9-1.900 1.100-.5 2.600h-3.4l-.5-2.600-1.900-1.100-2.500.9-1.700-2.900 2-1.700v-2.200l-2-1.700 1.700-2.900 2.500.9 1.900-1.100z',
}

export function Icon({ name }: { name: keyof typeof ICONS }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={ICONS[name]} />
    </svg>
  )
}

// ── Small pieces ──

export const CloseButton = ({ label, onClick }: { label: string; onClick: () => void }) => (
  <button type="button" className="round small" aria-label={label} onClick={onClick}><Icon name="close" /></button>
)

export function Loading() {
  return <p className="loading" role="status"><span className="sr-only">Loading</span><i /><i /><i /></p>
}

export function Trouble({ error }: { error: ApiError }) {
  return (
    <section className="page ask">
      <title>Something went wrong - Socks</title>
      <HangingSock name="lost" />
      <h1 className="display">{error.status === 404 ? 'Not found' : 'Something went wrong'}</h1>
      <p className="lead">{error.message}</p>
      <Link className="btn go" to="/">Back to the start</Link>
    </section>
  )
}

/** A number that rolls to its new value. */
export function Rolling({ value }: { value: number }) {
  const [shown, setShown] = useState(value)
  const from = useRef(value)
  useEffect(() => {
    const start = from.current
    if (start === value) return
    if (matchMedia('(prefers-reduced-motion: reduce)').matches || document.hidden) {
      from.current = value
      setShown(value)
      return
    }
    const began = performance.now()
    let frame = requestAnimationFrame(function step(now) {
      const t = Math.min(1, Math.max(0, (now - began) / 420))
      const next = t === 1 ? value : Math.round((start + (value - start) * (1 - (1 - t) ** 3)) * 10) / 10
      from.current = next
      setShown(next)
      if (t < 1) frame = requestAnimationFrame(step)
    })
    return () => cancelAnimationFrame(frame)
  }, [value])
  return <>{shown}</>
}

interface FieldProps {
  /** Left out when a label for this id is already on the page. */
  label?: string
  id?: string
  value: string
  onChange: (value: string) => void
  error?: string
  prefix?: string
  hint?: string
  type?: 'text' | 'date'
  numeric?: boolean
  autoFocus?: boolean
}

export function Field({ label, id: ownId, value, onChange, error, prefix, hint, type = 'text', numeric, autoFocus }: FieldProps) {
  const madeId = useId()
  const id = ownId ?? madeId
  return (
    <div className="field">
      {label && <label htmlFor={id}>{label}</label>}
      <span className={`box${error ? ' is-wrong' : ''}`}>
        {prefix && <span className="prefix">{prefix}</span>}
        <input
          id={id} type={type} value={value} autoComplete="off" autoFocus={autoFocus}
          inputMode={numeric ? 'decimal' : undefined}
          aria-invalid={error ? true : undefined} aria-describedby={`${id}-note`}
          onChange={(event) => onChange(event.target.value)}
        />
      </span>
      <span id={`${id}-note`} className={error ? 'wrong' : 'hint'}>{error || hint}</span>
    </div>
  )
}

/** Move the keyboard to the first thing marked wrong, once React has drawn it. */
export const focusFirstError = () =>
  setTimeout(() => document.querySelector<HTMLElement>('main [aria-invalid="true"], dialog[open] [aria-invalid="true"], main [data-unanswered]')?.focus())

// ── Dialogs ──

export function Dialog({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      ref={ref} className="dialog" aria-labelledby={id}
      onCancel={(event) => { event.preventDefault(); onClose() }}
      // The browser can close it without asking. Left unnoticed, it would never open again.
      onClose={({ currentTarget }) => { if (currentTarget.isConnected && !currentTarget.open) onClose() }}
      onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}
    >
      <div className="dialog-inner">
        <h2 id={id}>{title}</h2>
        {children}
      </div>
    </dialog>
  )
}

/** False once the page was left, so an answer that comes late doesn't pull anyone back. */
export function useHere() {
  const here = useRef(true)
  useEffect(() => {
    here.current = true
    return () => { here.current = false }
  }, [])
  return here
}

// ── Messages and "are you sure" ──

interface Question {
  title: string
  note: string
  action?: string
  /** Nothing is lost by saying yes, so the button is not red. */
  safe?: boolean
}

interface Talk {
  say: (text: string, isError?: boolean) => void
  confirm: (question: Question) => Promise<boolean>
}

const TalkContext = createContext<Talk | null>(null)
export const useTalk = () => useContext(TalkContext)!

/** Sends a change, says how it went, then loads the page's data again. */
export function useRun(reload: () => void) {
  const { say } = useTalk()
  return async (url: string, body: object) => {
    try {
      say((await post(url, body)).message)
    } catch (problem) {
      say((problem as ApiError).message, true)
    }
    reload()
  }
}

export function TalkProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<{ text: string; isError: boolean; id: number } | null>(null)
  const [asking, setAsking] = useState<(Question & { answer: (yes: boolean) => void }) | null>(null)

  useEffect(() => {
    // An error stays until it is dismissed.
    if (!toast || toast.isError) return
    const timer = setTimeout(() => setToast(null), 5000)
    return () => clearTimeout(timer)
  }, [toast])

  const [talk] = useState<Talk>({
    say: (text, isError = false) => setToast({ text, isError, id: Date.now() }),
    confirm: (question) => new Promise((resolve) => setAsking({
      ...question,
      answer: (yes) => { setAsking(null); resolve(yes) },
    })),
  })

  return (
    <TalkContext value={talk}>
      {children}
      <div className="toasts" role="status">
        {toast && (
          <p key={toast.id} className={`toast${toast.isError ? ' is-error' : ''}`}>
            {!toast.isError && <Icon name="check" />}
            {toast.text}
            <button type="button" aria-label="Dismiss" onClick={() => setToast(null)}><Icon name="close" /></button>
          </p>
        )}
      </div>
      {asking && (
        <Dialog title={asking.title} onClose={() => asking.answer(false)}>
          <p>{asking.note}</p>
          <div className="actions">
            <button className="btn" type="button" autoFocus onClick={() => asking.answer(false)}>Cancel</button>
            <button className={`btn ${asking.safe ? 'go' : 'danger'}`} type="button" onClick={() => asking.answer(true)}>{asking.action ?? 'Delete'}</button>
          </div>
        </Dialog>
      )}
    </TalkContext>
  )
}
