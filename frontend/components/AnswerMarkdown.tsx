'use client'

import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

interface AnswerMarkdownProps {
  content: string
  onCitationClick?: (page: number, label: string) => void
}

// The backend cites evidence as [p6:c257] or [p6:image]; turn those into links we can render as chips
const linkCitations = (content: string) =>
  content.replace(/\[p(\d+):([\w-]+)\](?!\()/g, (_, page, label) => ` [p. ${page}](#cite-${page}-${label})`)

export default function AnswerMarkdown({ content, onCitationClick }: AnswerMarkdownProps) {
  return (
    <div className="answer">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => {
            const citation = href?.match(/^#cite-(\d+)-(.+)$/)
            if (!citation) {
              return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
            }
            if (!onCitationClick) return <span className="text-xs font-semibold text-cite">{children}</span>
            return (
              <button
                type="button"
                onClick={() => onCitationClick(Number(citation[1]), citation[2])}
                className="mx-0.5 whitespace-nowrap rounded-md bg-cite/10 px-1.5 py-0.5 align-baseline text-xs font-semibold text-cite transition-colors hover:bg-cite/20"
                title={`Open page ${citation[1]}`}
              >
                {children}
              </button>
            )
          },
          table: ({ children }) => (
            <div className="my-4 overflow-x-auto rounded-lg border">
              <table className="my-0 w-full text-sm [&_td]:px-3 [&_td]:py-2 [&_th]:bg-raised [&_th]:px-3 [&_th]:py-2">{children}</table>
            </div>
          ),
        }}
      >
        {linkCitations(content)}
      </ReactMarkdown>
    </div>
  )
}
