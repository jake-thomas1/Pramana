'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { LogoMark } from '@/components/Logo'
import { isDemo } from '@/lib/demo'
import { ArrowLeft, Check, CircleSlash, Loader2, Play, TriangleAlert, X } from 'lucide-react'
import { toast } from 'sonner'
import AnswerMarkdown from '@/components/AnswerMarkdown'
import ThemeToggle from '@/components/ThemeToggle'

type Suite = 'core' | 'multistep'
type Mode = 'standard' | 'agent'
type Outcome = 'correct' | 'wrong' | 'refused' | 'error'

interface Result {
  id: string
  category: string
  question: string
  expected: string
  outcome: Outcome
  cited: boolean | null
  answer: string
  seconds: number | null
}

interface Report {
  id: string
  created_at: string
  commit: string | null
  note: string
  suite: Suite
  mode: Mode
  models: Record<string, string>
  summary: {
    scored: number
    errors: number
    accuracy: number | null
    refusal: number | null
    citation: number | null
    median_seconds: number | null
    max_seconds: number | null
    categories: Record<string, { correct: number; total: number }>
  }
  retrieval: { method: string; hit_at_3: number; hit_at_10: number; mrr: number }[]
  results: Result[]
}

interface EvalData {
  status: { running: boolean; done: number; total: number; error: string | null }
  reports: Report[]
}

const categoryLabels: Record<string, string> = {
  text: 'Facts in text',
  table: 'Values in tables',
  reasoning: 'Compare or calculate',
  multistep: 'Several steps',
  unanswerable: 'Not in the documents',
}

const suiteLabels: Record<Suite, string> = { core: 'Everyday questions', multistep: 'Multi-step questions' }
const modeLabels: Record<Mode, string> = { standard: 'Normal mode', agent: 'Agent mode' }

const outcomes: Record<Outcome, { label: string; icon: typeof Check; className: string }> = {
  correct: { label: 'Correct', icon: Check, className: 'text-accent' },
  wrong: { label: 'Wrong', icon: X, className: 'text-danger' },
  refused: { label: 'Said not found', icon: CircleSlash, className: 'text-cite' },
  error: { label: 'Call failed', icon: TriangleAlert, className: 'text-muted' },
}

const percent = (value: number | null) => (value === null ? '–' : `${Math.round(value * 100)}%`)
const formatDate = (value: string) =>
  new Date(value).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })

function Tile({ label, value, detail, change }: { label: string; value: string; detail: string; change?: string }) {
  return (
    <div className="bg-panel p-5">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-2 font-serif text-4xl font-medium">{value}</p>
      <p className="mt-2 text-sm text-muted">{detail}</p>
      {change && <p className="mt-1 text-sm">{change}</p>}
    </div>
  )
}

function Bar({ label, value, text, title }: { label: string; value: number; text: string; title: string }) {
  return (
    <div className="group grid grid-cols-[9.5rem_1fr_3.5rem] items-center gap-3 py-2 text-sm" title={title}>
      <span>{label}</span>
      <span className="h-3 rounded-r bg-raised">
        <span className="block h-full rounded-r bg-accent transition-opacity group-hover:opacity-80" style={{ width: `${value * 100}%` }} />
      </span>
      <span className="text-right tabular-nums">{text}</span>
    </div>
  )
}

export default function EvalsPage() {
  const [data, setData] = useState<EvalData | null>(null)
  const [loadError, setLoadError] = useState('')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [onlyMisses, setOnlyMisses] = useState(false)
  const [note, setNote] = useState('')
  const [suite, setSuite] = useState<Suite>('core')
  const [mode, setMode] = useState<Mode>('standard')

  const load = useCallback(async () => {
    const response = await fetch('/api/evals').catch(() => null)
    const body = await response?.json().catch(() => null)
    if (response?.ok) {
      setData(body)
      setLoadError('')
    } else {
      setLoadError(body?.error ?? 'Cannot load the evaluations.')
    }
  }, [])

  useEffect(() => { load() }, [load])

  const running = data?.status.running ?? false
  useEffect(() => {
    if (!running) return
    const timer = setInterval(load, 2000)
    return () => clearInterval(timer)
  }, [running, load])

  const start = async () => {
    const response = await fetch('/api/evals', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ note, suite, mode }),
    }).catch(() => null)
    if (!response?.ok) {
      const body = await response?.json().catch(() => null)
      toast.error(body?.error ?? 'Cannot start the evaluation.')
    } else {
      setNote('')
      setSelectedId(null)
    }
    load()
  }

  const reports = data?.reports ?? []
  const index = Math.max(0, reports.findIndex((report) => report.id === selectedId))
  const report = reports[index]
  // Scores only compare within the same set of questions
  const previous = reports.slice(index + 1).find((item) => item.suite === report.suite)

  const change = (key: 'accuracy' | 'refusal' | 'citation') => {
    const now = report?.summary[key]
    const before = previous?.summary[key]
    if (now == null || before == null) return undefined
    const versus = previous!.mode === report!.mode ? 'the run before' : modeLabels[previous!.mode].toLowerCase()
    const points = Math.round(now * 100) - Math.round(before * 100)
    return points === 0 ? `Same as ${versus}` : `${points > 0 ? '▲ Up' : '▼ Down'} ${Math.abs(points)} points from ${versus}`
  }

  const results = report?.results.filter((result) => !onlyMisses || result.outcome !== 'correct') ?? []
  const answerable = report?.results.filter((item) => item.category !== 'unanswerable' && item.outcome !== 'error') ?? []
  const correct = answerable.filter((item) => item.outcome === 'correct')
  const unanswerable = report?.summary.categories.unanswerable

  return (
    <div className="min-h-dvh">
      <header className="flex h-16 items-center gap-3 border-b px-4 sm:px-6">
        <Link href="/" className="icon-button" aria-label="Back to chat" title="Back to chat"><ArrowLeft className="h-[18px] w-[18px]" /></Link>
        <LogoMark className="h-6 w-6" />
        <p className="flex-1 text-sm font-medium">Pramana evaluation</p>
        <ThemeToggle />
      </header>

      <main className="mx-auto max-w-5xl space-y-12 px-4 py-10 sm:px-6">
        <section className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-xl">
            <h1 className="font-serif text-4xl font-medium">How often is Pramana right?</h1>
            <p className="mt-3 leading-7 text-muted">
              A fixed set of questions about three public reports, scored by rules against answers checked in the PDFs.
            </p>
          </div>
          {running ? (
            <div className="w-full lg:w-72" role="status">
              <p className="flex items-center gap-2 text-sm"><Loader2 className="h-4 w-4 animate-spin" />
                Question {Math.min(data!.status.done + 1, data!.status.total || 1)} of {data!.status.total || '…'}
              </p>
              <div className="mt-3 h-1.5 rounded bg-raised">
                <div className="h-full rounded bg-accent transition-all" style={{ width: `${(data!.status.done / (data!.status.total || 1)) * 100}%` }} />
              </div>
            </div>
          ) : !isDemo && (
            <form className="flex w-full flex-wrap gap-2 lg:w-[27rem]" onSubmit={(event) => { event.preventDefault(); start() }}>
              <select value={suite} onChange={(event) => setSuite(event.target.value as Suite)} aria-label="Questions" className="h-10 min-w-0 flex-1 rounded-lg border bg-panel px-2 text-sm">
                {Object.entries(suiteLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
              <select value={mode} onChange={(event) => setMode(event.target.value as Mode)} aria-label="Mode" className="h-10 min-w-0 flex-1 rounded-lg border bg-panel px-2 text-sm">
                {Object.entries(modeLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
              <input
                value={note}
                onChange={(event) => setNote(event.target.value)}
                maxLength={200}
                aria-label="What changed since the last run"
                placeholder="What changed? (optional)"
                className="h-10 min-w-0 flex-1 rounded-lg border bg-panel px-3 text-sm placeholder:text-muted"
              />
              <button type="submit" disabled={!data} className="inline-flex h-10 shrink-0 items-center gap-2 rounded-lg bg-accent px-4 text-sm font-medium text-on-accent disabled:opacity-50">
                <Play className="h-4 w-4" />Run evaluation
              </button>
            </form>
          )}
        </section>

        {(loadError || data?.status.error) && (
          <p role="alert" className="rounded-lg border border-danger/40 p-4 text-sm text-danger">{loadError || data?.status.error}</p>
        )}
        {data && !report && !running && <p className="border-y py-10 text-muted">No evaluation has been run yet. A run takes a few minutes and uses your API keys.</p>}

        {report && (
          <>
            <section>
              <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-muted">
                <select value={report.id} onChange={(event) => setSelectedId(event.target.value)} aria-label="Evaluation run" className="h-9 max-w-full rounded-lg border bg-panel px-2 text-ink">
                  {reports.map((item) => <option key={item.id} value={item.id}>{`${formatDate(item.created_at)} – ${suiteLabels[item.suite]}, ${modeLabels[item.mode].toLowerCase()}${item.note && ` – ${item.note}`}`}</option>)}
                </select>
                {report.commit && <span>Code version {report.commit}</span>}
                <span>Answers by {report.models.answers}</span>
              </div>
              <div className="grid gap-px overflow-hidden rounded-xl border bg-line sm:grid-cols-2 lg:grid-cols-4">
                <Tile label="Correct answers" value={percent(report.summary.accuracy)} detail={`${correct.length} of ${answerable.length} answerable questions`} change={change('accuracy')} />
                <Tile label="Right page cited" value={percent(report.summary.citation)} detail={`${correct.filter((item) => item.cited).length} of ${correct.length} correct answers`} change={change('citation')} />
                <Tile label="Admits it doesn’t know" value={percent(report.summary.refusal)} detail={`${unanswerable?.correct ?? 0} of ${unanswerable?.total ?? 0} questions with no answer`} change={change('refusal')} />
                <Tile label="Typical answer time" value={report.summary.median_seconds === null ? '–' : `${report.summary.median_seconds}s`} detail={`Slowest ${report.summary.max_seconds ?? '–'}s`} />
              </div>
              {report.summary.errors > 0 && <p className="mt-3 text-sm text-danger">{report.summary.errors} questions could not be scored because an API call failed. They are left out of the figures.</p>}
            </section>

            <div className="grid gap-12 lg:grid-cols-2">
              <section>
                <h2 className="font-serif text-2xl font-medium">Correct by question type</h2>
                <div className="mt-4">
                  {Object.entries(report.summary.categories).map(([name, { correct: right, total }]) => (
                    <Bar key={name} label={categoryLabels[name] ?? name} value={total ? right / total : 0} text={`${right}/${total}`} title={`${categoryLabels[name] ?? name}: ${right} of ${total} correct`} />
                  ))}
                </div>
              </section>
              <section>
                <h2 className="font-serif text-2xl font-medium">Right page in the top 3 results</h2>
                <div className="mt-4">
                  {report.retrieval.map((item) => (
                    <Bar key={item.method} label={item.method === 'Combined' ? 'All three combined' : `${item.method} only`} value={item.hit_at_3} text={percent(item.hit_at_3)} title={`${item.method}: ${percent(item.hit_at_3)} in the top 3, ${percent(item.hit_at_10)} in the top 10, mean reciprocal rank ${item.mrr.toFixed(2)}`} />
                  ))}
                </div>
                <p className="mt-3 text-sm text-muted">Search alone, before any AI model reads the pages.</p>
              </section>
            </div>

            <section>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="font-serif text-2xl font-medium">Every question</h2>
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={onlyMisses} onChange={(event) => setOnlyMisses(event.target.checked)} className="h-4 w-4 accent-accent" />Only show misses</label>
              </div>
              <div className="mt-4 divide-y border-y">
                {results.map((result) => {
                  const { label, icon: Icon, className } = outcomes[result.outcome]
                  return (
                    <details key={result.id} className="group py-1">
                      <summary className="flex cursor-pointer flex-col gap-1 rounded py-3 text-sm hover:text-accent sm:flex-row sm:items-start sm:gap-4">
                        <span className={`flex w-36 shrink-0 items-center gap-2 font-medium ${className}`}><Icon className="h-4 w-4" />{label}</span>
                        <span className="flex-1">{result.question}</span>
                        <span className="shrink-0 tabular-nums text-muted">{result.seconds === null ? '' : `${result.seconds.toFixed(1)}s`}</span>
                      </summary>
                      <div className="grid gap-5 pb-5 sm:grid-cols-[1fr_2fr] sm:pl-40">
                        <div className="text-sm">
                          <p className="text-muted">Expected</p>
                          <p className="mt-1">{result.expected}</p>
                          {result.cited !== null && <p className="mt-3 text-muted">{result.cited ? 'Cited the right page' : 'Did not cite the right page'}</p>}
                        </div>
                        <div className="min-w-0 text-sm">
                          <p className="mb-1 text-muted">{result.outcome === 'error' ? 'Error' : 'Pramana answered'}</p>
                          <AnswerMarkdown content={result.answer} />
                        </div>
                      </div>
                    </details>
                  )
                })}
                {results.length === 0 && <p className="py-6 text-sm text-muted">No misses in this run.</p>}
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  )
}
