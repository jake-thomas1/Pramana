import { Calculator, CircleAlert, Eye, FileText, ListChecks, Search } from 'lucide-react'

export interface AgentStep {
  tool: string
  title: string
  detail: string
}

const icons: Record<string, typeof Search> = {
  search: Search,
  read_page: FileText,
  look_at_page: Eye,
  calculate: Calculator,
  check: ListChecks,
  error: CircleAlert,
}

/** The steps the agent took, in order. */
export default function AgentSteps({ steps }: { steps: AgentStep[] }) {
  return (
    <ol className="space-y-3 text-sm">
      {steps.map((step, index) => {
        const Icon = icons[step.tool] ?? Search
        return (
          <li key={index} className="flex gap-3">
            <Icon className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden />
            <div className="min-w-0">
              <p className="break-words">{step.title}</p>
              <p className="break-words text-muted">{step.detail}</p>
            </div>
          </li>
        )
      })}
    </ol>
  )
}
