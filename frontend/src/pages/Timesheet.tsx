import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { ApiError, fromIso, post, useData, type Day, type Made, type Period, type Refusal, type Sheet } from '../api'
import { DayTile, Hours, isBlank, isReady, sameLabel, type Look } from '../days'
import { preloadPaper } from '../Paper'
import { PeriodBar, useStepped } from '../PeriodBar'
import { PeriodBox } from '../PeriodBox'
import { HangingSocks } from '../Sock'
import { addHours, readDay, sayHours, toHours, type Times } from '../time'
import { Field, focusFirstError, Icon, Loading, Rolling, Trouble } from '../ui'

// What someone said about one day. "open" means picked, but not answered yet.
interface Answer {
  picked: boolean
  kind: 'open' | 'missed' | 'part' | 'custom'
  skipped: number[]
  times: Times
}

interface Draft {
  emplid: string
  answers: Record<number, Answer>
}

// ── Answers survive a refresh, Back and "Change something", until a new start ──

const draftKey = (name: string, period: number) => `socks ${name}, ${period}`

// Kept apart from the answers, so changing the pay period doesn't ask for it again.
const emplidKey = (name: string) => `socks ${name}, EMPLID`

export function clearDraft(name: string, period: number) {
  sessionStorage.removeItem(draftKey(name, period))
  sessionStorage.removeItem(emplidKey(name))
}

function loadDraft(sheet: Sheet, period: number): Draft {
  const draft: Draft = { emplid: sessionStorage.getItem(emplidKey(sheet.employee.name)) ?? '', answers: {} }
  try {
    const saved = JSON.parse(sessionStorage.getItem(draftKey(sheet.employee.name, period)) ?? 'null') as Draft['answers'] | null
    if (!saved) return draft
    for (const [n, answer] of Object.entries(saved)) {
      // The schedule can have changed since. Keep only answers that still fit.
      const day = sheet.days[Number(n)]!
      const fits = day.rest === 'worked'
        ? answer.kind !== 'part' || answer.skipped.every((shift) => shift < day.shifts.length)
        : answer.kind === 'custom'
      if (fits) draft.answers[Number(n)] = answer
    }
  } catch { /* unreadable: start clean */ }
  return draft
}

// ── Page ──

export function TimesheetPage() {
  preloadPaper()
  const [params] = useSearchParams()
  const name = params.get('employee') ?? ''
  const period = params.get('period') ?? ''
  // The last period stays on screen while the next one loads, so the arrows don't blink.
  const { data, error } = useData<Sheet>(`/api/timesheet?${new URLSearchParams({ employee: name, period })}`, true)
  if (error) return <Trouble error={error} />
  if (!data) return <Loading />
  if (!data.period || params.get('step') === 'period') return <PickPeriod sheet={data} />
  return <Questions key={`${name} ${data.period.number}`} sheet={data} period={data.period} />
}

function Who({ name, period, onChange }: { name: string; period?: Period; onChange?: string }) {
  return (
    <>
      <HangingSocks names={[name]} size={170} />
      <p className="who">
        <strong>{name}</strong>{period && <span>{period.range}</span>}
        {onChange && <Link className="link" to={onChange} aria-label="Change pay period">Change</Link>}
      </p>
    </>
  )
}

function PickPeriod({ sheet }: { sheet: Sheet }) {
  const navigate = useNavigate()
  const { employee, period, choices: { near, all } } = sheet
  const choices = all.length ? all : near
  const to = (number: number) => `/timesheet?${new URLSearchParams({ employee: employee.name, period: String(number) })}`
  return (
    <section className="page ask">
      <title>{`${employee.name}, pay period - Socks`}</title>
      <Who name={employee.name} />
      <h1 className="display">{choices.length ? 'Which pay period?' : 'No pay periods yet'}</h1>
      {choices.length > 0 ? (
        <>
          <p className="lead">Type its number, or a date in it like 12/3.</p>
          <PeriodBox choices={choices} start={period?.number} onPick={(number) => navigate(to(number))} />
        </>
      ) : <Link className="btn go" to="/pay-periods">Add a pay period</Link>}
      <BackLink to={period ? to(period.number) : '/'} />
    </section>
  )
}

function BackLink({ to }: { to: string }) {
  return <Link className="back" to={to}><Icon name="back" />Back</Link>
}

function Questions({ sheet, period }: { sheet: Sheet; period: Period }) {
  const { employee, days } = sheet
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [draft, setDraft] = useState(() => loadDraft(sheet, period.number))
  const [refused, setRefused] = useState<Refusal>({})
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    sessionStorage.setItem(draftKey(employee.name, period.number), JSON.stringify(draft.answers))
    sessionStorage.setItem(emplidKey(employee.name), draft.emplid)
  }, [draft, employee.name, period.number])

  const url = (step = '') => `/timesheet?${new URLSearchParams({
    employee: employee.name, period: String(period.number), ...(step && { step }),
  })}`
  const stepped = useStepped()
  const asksEmplid = !employee.emplid
  const asked = params.get('step')
  // Nothing comes before a missing EMPLID.
  const step = asksEmplid && (!draft.emplid || asked === 'emplid') ? 'emplid' : asked === 'days' ? 'days' : 'change'

  async function send(changes: 'none' | 'some') {
    if (busy) return
    setBusy(true)
    setRefused({})
    try {
      const made = await post<Made>('/api/timesheet', {
        employee: employee.name,
        period: String(period.number),
        emplid: draft.emplid,
        changes,
        answers: Object.entries(draft.answers)
          .filter(([, answer]) => answer.picked)
          .map(([day, { kind, skipped, times }]) => ({ day: Number(day), kind, skipped, times: readDay(times).shown })),
      })
      navigate('/timesheet/done', { state: made })
    } catch (problem) {
      const body = (problem as ApiError).body ?? { error: String(problem) }
      setRefused(body)
      setBusy(false)
      if (body.emplidError) navigate(url('emplid'))
      focusFirstError()
    }
  }

  const trouble = refused.error && (
    <p className="alert" role="alert">
      {refused.error}{' '}
      {refused.fixSchedule && <Link to={`/employees/edit?${new URLSearchParams({ name: employee.name })}`}>Fix the schedule</Link>}
    </p>
  )

  return (
    <section className={`page ask${stepped ? ' is-still' : ''}`} key={step}>
      <title>{`${employee.name}, ${period.range} - Socks`}</title>
      {step === 'change' ? (
        <>
          <Who name={employee.name} />
          <PeriodBar
            choices={sheet.choices.all.length ? sheet.choices.all : sheet.choices.near} number={period.number} listUrl={url('period')}
            to={(number) => `/timesheet?${new URLSearchParams({ employee: employee.name, period: String(number) })}`}
          />
        </>
      ) : <Who name={employee.name} period={period} onChange={url('period')} />}

      {step === 'emplid' && (
        <AskEmplid
          start={draft.emplid} refusal={refused.emplidError}
          onDone={(emplid) => { setDraft({ ...draft, emplid }); setRefused({}); navigate(url()) }}
        />
      )}

      {step === 'change' && (
        <>
          <h1 className="display">Did anything change?</h1>
          <p className="lead">
            {sheet.usualDays ? `Your usual ${/,| and /.test(sheet.usualDays) ? 'days are' : 'day is'} ${sheet.usualDays}.` : 'You have no usual days saved.'}
            {sheet.closedDays.length > 0 && ` The college is closed ${listDays(sheet.closedDays)}, so ${sheet.closedDays.length === 1 ? "it won't" : "they won't"} be counted.`}
          </p>
          {trouble}
          <div className="choices">
            <button type="button" className="choice is-no" disabled={busy} onClick={() => send('none')}>
              <strong>no</strong>
              <span>Make my timesheet</span>
              <i>{busy ? <Dots /> : <Icon name="arrow" />}</i>
            </button>
            <Link className="choice is-yes" to={url('days')}>
              <strong>yes</strong>
              <span>Something changed</span>
              <i><Icon name="arrow" /></i>
            </Link>
          </div>
          <BackLink to={asksEmplid ? url('emplid') : '/'} />
        </>
      )}

      {step === 'days' && (
        <AskDays
          days={days} draft={draft} refusal={refused} busy={busy} trouble={trouble} back={url()}
          onChange={(answers) => { setDraft({ ...draft, answers }); if (refused.dayErrors || refused.error) setRefused({}) }}
          onSend={() => send('some')}
        />
      )}
    </section>
  )
}

const Dots = () => <span className="dots"><b /><b /><b /></span>

/** "Wed, Nov 25" alone, or "Wed Nov 25, Fri Nov 27 and Sat Nov 28". */
function listDays(names: string[]) {
  if (names.length === 1) return names[0]
  const plain = names.map((name) => name.replace(',', ''))
  return `${plain.slice(0, -1).join(', ')} and ${plain.at(-1)}`
}

function AskEmplid({ start, refusal, onDone }: { start: string; refusal?: string; onDone: (emplid: string) => void }) {
  const [text, setText] = useState(start)
  const [error, setError] = useState(refusal)
  return (
    <>
      <h1 className="display">What's your EMPLID?</h1>
      <p className="lead">You'll only be asked once.</p>
      <form
        className="emplid" noValidate
        onSubmit={(event) => {
          event.preventDefault()
          const typed = text.trim()
          if (/^\d+$/.test(typed)) onDone(typed)
          else { setError(typed ? 'Use numbers only.' : 'Type your EMPLID.'); focusFirstError() }
        }}
      >
        <Field label="EMPLID" value={text} numeric autoFocus error={error} onChange={(value) => { setText(value); setError('') }} />
        <button className="btn go" type="submit">Continue <Icon name="arrow" /></button>
      </form>
      <BackLink to="/" />
    </>
  )
}

// ── "Which days were different?" ──

interface AskDaysProps {
  days: Day[]
  draft: Draft
  refusal: Refusal
  busy: boolean
  trouble: React.ReactNode
  back: string
  onChange: (answers: Record<number, Answer>) => void
  onSend: () => void
}

function usualHours(day: Day) {
  return toHours(day.shifts.reduce((sum, shift) => sum + shift.minutes, 0))
}

function hoursOf(day: Day, answer?: Answer) {
  if (!answer?.picked || answer.kind === 'open') return usualHours(day)
  if (answer.kind === 'missed') return 0
  if (answer.kind === 'custom') return readDay(answer.times).hours
  return toHours(day.shifts.reduce((sum, shift, n) => sum + (answer.skipped.includes(n) ? 0 : shift.minutes), 0))
}

function lookOf(day: Day, answer?: Answer): [Look, string] {
  if (!answer?.picked) return [day.rest, { worked: 'Worked', off: 'Off', closed: 'Closed' }[day.rest]]
  if (answer.kind === 'open') return ['open', 'What happened?']
  if (answer.kind === 'missed') return ['missed', 'Missed']
  if (answer.kind === 'part') return answer.skipped.length === day.shifts.length ? ['missed', 'Missed'] : ['extra', 'Part missed']
  return ['extra', day.rest === 'worked' ? 'Different' : 'Extra']
}

function AskDays({ days, draft, refusal, busy, trouble, back, onChange, onSend }: AskDaysProps) {
  const { answers } = draft
  const [sent, setSent] = useState(false)
  // Only a day picked by hand takes the keyboard, not one restored from a draft.
  const justPicked = useRef<number | null>(null)
  const lastTyped = useRef<number | null>(null)

  const set = (n: number, change: Partial<Answer>) => onChange({ ...answers, [n]: { ...answers[n]!, ...change } })

  function toggle(n: number) {
    const day = days[n]!
    const before = answers[n]
    const works = day.rest === 'worked'
    if (before?.picked) {
      onChange({ ...answers, [n]: { ...before, picked: false } })
      return
    }
    justPicked.current = n
    // An off day was clearly worked. Any other day has to say what happened.
    onChange({ ...answers, [n]: { picked: true, kind: works ? 'open' : 'custom', skipped: [], times: before?.times ?? day.times } })
  }

  const picked = days.flatMap((day, n) => (answers[n]?.picked ? [{ day, n, answer: answers[n] }] : []))
  const typed = picked.filter(({ answer }) => answer.kind === 'custom')
  const blank = typed.filter(({ answer }) => isBlank(answer.times))
  const ready = typed.filter(({ answer }) => isReady(answer.times))
  const source = ready.find(({ n }) => n === lastTyped.current) ?? ready[0]
  const total = addHours(days.map((day, n) => hoursOf(day, answers[n])))

  function send() {
    setSent(true)
    if (picked.some(({ answer }) => answer.kind === 'open' || (answer.kind === 'custom' && !isReady(answer.times)))) focusFirstError()
    else onSend()
  }

  return (
    <form noValidate onSubmit={(event) => { event.preventDefault(); send() }}>
      <h1 className="display">Which days were different?</h1>
      <p className="lead">Tap them. Everything else stays the way it is.</p>

      <div className="tiles" role="group" aria-label="Days in this pay period">
        {days.map((day, n) => {
          const [look, state] = lookOf(day, answers[n])
          const date = fromIso(day.date)
          return (
            <DayTile
              key={day.date} name={day.name.slice(0, 3)} date={date.getDate()}
              month={n === 0 || date.getDate() === 1 ? day.name.slice(5, 8) : undefined}
              label={day.name} state={state} look={look} picked={Boolean(answers[n]?.picked)} onPick={() => toggle(n)}
            />
          )
        })}
      </div>

      {trouble}

      <div className="day-rows">
        {picked.map(({ day, n, answer }) => {
          const focus = justPicked.current === n
          const error = refusal.dayErrors?.[n]
          const parts = day.shifts.length > 1
          const choose = (kind: Answer['kind'], skipped: number[] = []) => {
            justPicked.current = kind === 'custom' ? n : null
            set(n, { kind: kind === 'part' && !skipped.length ? 'open' : kind, skipped })
          }
          return (
            <section key={n} className={`day-row card is-${answer.kind}`} aria-label={day.name}>
              <header>
                <h2>{day.name}</h2>
                <button type="button" className="round small" aria-label={`Undo ${day.name}`} onClick={() => toggle(n)}><Icon name="close" /></button>
              </header>
              {day.rest === 'worked' && (
                <div className="picks" role="group" aria-label={`What happened on ${day.name}?`}>
                  <button type="button" className="pick" aria-pressed={answer.kind === 'missed'} autoFocus={focus}
                    data-unanswered={sent && answer.kind === 'open' ? '' : undefined} onClick={() => choose('missed')}>Missed it</button>
                  {parts && day.shifts.map((shift, at) => {
                    const on = answer.kind === 'part' && answer.skipped.includes(at)
                    const before = answer.kind === 'part' ? answer.skipped : []
                    return (
                      <button key={shift.text} type="button" className="pick" aria-pressed={on}
                        onClick={() => choose('part', on ? before.filter((other) => other !== at) : [...before, at])}>Missed {shift.text}</button>
                    )
                  })}
                  <button type="button" className="pick" aria-pressed={answer.kind === 'custom'} onClick={() => choose('custom')}>Different hours</button>
                </div>
              )}
              {answer.kind === 'open' && (
                sent || error
                  ? <p className="said wrong" role="alert">{error ?? `Say what happened on ${day.name}.`}</p>
                  : <p className="said hint">Usually {day.shifts.map((shift) => shift.text).join(', ')}, {sayHours(usualHours(day))}</p>
              )}
              {answer.kind === 'custom' && (
                <Hours
                  dayName={day.name} times={answer.times} sent={sent} serverError={error} autoFocus={focus}
                  onChange={(times) => { lastTyped.current = n; set(n, { times }) }}
                  same={source?.n === n && blank.length ? {
                    label: sameLabel(blank.map((other) => other.day.name)),
                    copy: () => onChange({
                      ...answers,
                      ...Object.fromEntries(blank.map((other) => [other.n, { ...other.answer, times: readDay(answer.times).shown }])),
                    }),
                  } : undefined}
                />
              )}
              {error && answer.kind !== 'open' && answer.kind !== 'custom' && <p className="said wrong" role="alert">{error}</p>}
            </section>
          )
        })}
      </div>

      <div className="dock">
        <Link className="round" to={back} aria-label="Back"><Icon name="back" /></Link>
        <p className="dock-total"><strong><Rolling value={total} /></strong> {total === 1 ? 'hour' : 'hours'}</p>
        <button className="btn go" type="submit" disabled={busy}>{busy ? 'Making it…' : 'Make my timesheet'} <Icon name="arrow" /></button>
      </div>
    </form>
  )
}
