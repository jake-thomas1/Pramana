import Link from 'next/link'
import { ArrowRight, Brain, FileText, Layers3, Search, Sparkles, ShieldCheck, Workflow } from 'lucide-react'

const pillars = [
  {
    icon: Search,
    title: 'Stop searching through files manually',
    description:
      'Teams waste time hunting across PDFs, notes, and presentations. Pramana is built to turn that scattered content into instant answers.',
  },
  {
    icon: Layers3,
    title: 'Unify context from multiple sources',
    description:
      'Our product keeps documents, visuals, and extracted text together so the answer is grounded in the full context, not just one file.',
  },
  {
    icon: ShieldCheck,
    title: 'Make retrieval reliable and explainable',
    description:
      'Every response is designed to be traceable back to the source material, helping teams trust the system and verify outputs quickly.',
  },
]

const stats = [
  { value: '1 place', label: 'for all document questions' },
  { value: 'Faster', label: 'than manual review workflows' },
  { value: 'Traceable', label: 'answers with source context' },
]

const steps = [
  'Ingest documents and preserve structure.',
  'Retrieve the most relevant passages and visuals.',
  'Generate answers with clear evidence and context.',
]

export default function WhyPage() {
  return (
    <main className="min-h-screen overflow-hidden text-ink bg-canvas">

      <section className="mx-auto flex min-h-screen max-w-7xl flex-col px-6 py-8 lg:px-10">
        <div className="mb-8 flex items-center justify-between rounded-2xl border px-5 py-4 bg-panel">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl text-on-accent bg-accent">
              <Brain className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold uppercase tracking-[0.2em] text-accent">Pramana</p>
              <p className="text-sm text-muted">Why we built this product</p>
            </div>
          </div>

          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold text-on-accent transition-all bg-accent"
          >
            Open product
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        <div className="grid flex-1 gap-8 lg:grid-cols-[1.15fr_0.85fr] lg:items-center">
          <div className="space-y-8">
            <div className="inline-flex items-center gap-2 rounded-full border px-4 py-2 text-sm font-medium text-accent bg-accent/10">
              <Sparkles className="h-4 w-4" />
              Built for teams that live in documents
            </div>

            <div className="space-y-5">
              <h1 className="max-w-3xl font-serif text-5xl font-semibold tracking-tight text-ink sm:text-6xl">
                We built Pramana so people can ask questions, not hunt for answers.
              </h1>
              <p className="max-w-2xl text-lg leading-8 text-muted">
                The product exists to remove the friction between information and action. Instead of manually opening PDFs,
                checking decks, and cross-referencing notes, Pramana brings the right context forward in one place.
              </p>
            </div>

            <div className="flex flex-wrap gap-3">
              <Link
                href="/"
                className="inline-flex items-center gap-2 rounded-xl px-5 py-3 text-sm font-semibold text-on-accent transition-all bg-accent"
              >
                Launch the chatbot
                <ArrowRight className="h-4 w-4" />
              </Link>

              <a
                href="#details"
                className="inline-flex items-center gap-2 rounded-xl border px-5 py-3 text-sm font-semibold text-ink transition-all bg-panel"
              >
                View the reasoning
              </a>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              {stats.map((stat) => (
                <div
                  key={stat.label}
                  className="rounded-2xl border p-5 bg-panel"
                >
                  <p className="text-2xl font-bold text-ink">{stat.value}</p>
                  <p className="mt-1 text-sm text-muted">{stat.label}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="relative">
            <div className="rounded-[2rem] border p-6 bg-panel">
              <div className="mb-5 flex items-center gap-3">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl text-accent bg-accent/10">
                  <FileText className="h-6 w-6" />
                </div>
                <div>
                  <p className="font-semibold text-ink">Why this matters</p>
                  <p className="text-sm text-muted">A product people can trust in real workflows</p>
                </div>
              </div>

              <div className="space-y-4" id="details">
                {pillars.map((pillar) => (
                  <div
                    key={pillar.title}
                    className="rounded-2xl border p-4 bg-panel"
                  >
                    <div className="mb-2 flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-xl text-accent bg-accent/10">
                        <pillar.icon className="h-5 w-5" />
                      </div>
                      <h2 className="text-base font-semibold text-ink">{pillar.title}</h2>
                    </div>
                    <p className="text-sm leading-6 text-muted">{pillar.description}</p>
                  </div>
                ))}
              </div>

              <div className="mt-6 rounded-2xl border p-5 bg-accent/10">
                <div className="flex items-start gap-3">
                  <Workflow className="mt-0.5 h-5 w-5 text-accent" />
                  <div>
                    <p className="font-semibold text-ink">How it works</p>
                    <ol className="mt-3 space-y-2 text-sm text-muted">
                      {steps.map((step, index) => (
                        <li key={step} className="flex gap-3">
                          <span className="inline-flex h-6 w-6 flex-none items-center justify-center rounded-full text-xs font-bold text-on-accent bg-accent">
                            {index + 1}
                          </span>
                          <span>{step}</span>
                        </li>
                      ))}
                    </ol>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>
    </main>
  )
}