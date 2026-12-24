'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { motion } from 'framer-motion'
import { ArrowUp, BarChart3, Check, ChevronRight, Copy, FileText, ListTree, Loader2, PanelLeft, SquarePen, TriangleAlert } from 'lucide-react'
import { toast } from 'sonner'
import type { Citation, StoredChatMessage, UploadedSource } from '@/app/page'
import AgentSteps, { type AgentStep } from './AgentSteps'
import AnswerMarkdown from './AnswerMarkdown'
import { LogoMark } from '@/components/Logo'
import { isDemo } from '@/lib/demo'
import ThemeToggle from './ThemeToggle'

interface ChatInterfaceProps {
  selectedSources: UploadedSource[]
  initialMessages?: StoredChatMessage[]
  isSourcesOpen: boolean
  onOpenSources: () => void
  onOpenCitation: (documentId: string, page: number) => void
  onNewChat?: () => void
  onMessagesChange?: (messages: StoredChatMessage[], titleHint: string) => void
}

interface RetrievedChunk {
  document_id: string
  page_number: number
  metadata?: { chunk_label?: string }
}

const suggestions = isDemo ? [
  'What was the total EBITDA in H1 FY26?',
  'What score did Sustainalytics give AEL, and what was the previous score?',
  'How long is the ropeway planned between Sonprayag and Kedarnath?',
] : [
  'Summarise the key points',
  'List the most important figures in a table',
  'What does this document say about risks?',
]

const agentSuggestions = isDemo ? [
  'What share of H1 FY26 EBITDA came from Airports?',
  'How did the Airports EBITDA margin change between H1 FY25 and H1 FY26?',
] : [
  'Which business grew fastest, and by how much?',
  'What share of the total came from the largest segment?',
  'Compare the two most recent periods and explain the change',
]

const AGENT_MODE_KEY = 'pramana-agent-mode'

type AgentEvent =
  | ({ type: 'step' } & AgentStep)
  | { type: 'answer'; answer: string; sources: RetrievedChunk[]; unverified: string[] }
  | { type: 'error'; error: string }

/** Read a stream that carries one JSON object per line. */
async function readEvents(response: Response, onEvent: (event: AgentEvent) => void) {
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    buffer += value ?? ''
    const lines = buffer.split('\n')
    buffer = lines.pop() ?? ''
    lines.filter(Boolean).forEach((line) => onEvent(JSON.parse(line)))
    if (done) return
  }
}

const getSelectionLabel = (sources: UploadedSource[]) => {
  if (sources.length === 0) return 'No files selected'
  return sources.length === 1 ? sources[0].name : `${sources.length} files selected`
}

const toCitations = (retrieved: RetrievedChunk[], sources: UploadedSource[]): Citation[] => {
  const byPage = new Map<string, Citation>()
  retrieved.forEach(({ document_id, page_number, metadata }) => {
    const key = `${document_id}#${page_number}`
    const citation = byPage.get(key) ?? {
      documentId: document_id,
      name: sources.find((source) => source.documentId === document_id)?.name ?? document_id,
      page: page_number,
      labels: [],
    }
    if (metadata?.chunk_label) citation.labels.push(metadata.chunk_label)
    byPage.set(key, citation)
  })
  return Array.from(byPage.values()).sort((a, b) => a.name.localeCompare(b.name) || a.page - b.page)
}

const formatTime = (timestamp: string) =>
  new Date(timestamp).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1500)
    } catch {
      toast.error('Could not copy the answer')
    }
  }

  return (
    <button type="button" onClick={copy} className="icon-button h-7 w-7" aria-label="Copy answer" title="Copy answer">
      {copied ? <Check className="h-3.5 w-3.5 text-accent" /> : <Copy className="h-3.5 w-3.5" />}
    </button>
  )
}

export default function ChatInterface({
  selectedSources,
  initialMessages = [],
  isSourcesOpen,
  onOpenSources,
  onOpenCitation,
  onNewChat = () => {},
  onMessagesChange = () => {},
}: ChatInterfaceProps) {
  const [messages, setMessages] = useState<StoredChatMessage[]>(initialMessages)
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [isAgent, setIsAgent] = useState(false)
  // Steps of the answer being worked on; null when the agent is not running
  const [liveSteps, setLiveSteps] = useState<AgentStep[] | null>(null)
  // A question asked while its files are still being read; it is sent once they are ready
  const [queuedQuestion, setQueuedQuestion] = useState<string | null>(null)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const lastQuestionRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const lastSavedMessagesRef = useRef(JSON.stringify(initialMessages))

  const readySources = selectedSources.filter((source) => source.status === 'completed' && source.documentId)
  const processingSources = selectedSources.filter((source) => source.status === 'uploading')
  const lastQuestionId = [...messages].reverse().find((message) => message.type === 'user')?.id
  const isBusy = isLoading || queuedQuestion !== null

  useEffect(() => {
    setIsAgent(window.localStorage.getItem(AGENT_MODE_KEY) === 'on')
  }, [])

  const toggleAgent = () => {
    window.localStorage.setItem(AGENT_MODE_KEY, isAgent ? 'off' : 'on')
    setIsAgent(!isAgent)
  }

  useEffect(() => {
    const signature = JSON.stringify(initialMessages)
    if (signature === lastSavedMessagesRef.current) return
    lastSavedMessagesRef.current = signature
    setMessages(initialMessages)
  }, [initialMessages])

  useEffect(() => {
    // When an answer arrives, show it from the question down instead of jumping to its end
    const answered = messages[messages.length - 1]?.type === 'assistant'
    if (answered) lastQuestionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    else messagesEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, isBusy, liveSteps?.length])

  useEffect(() => {
    const firstQuestion = messages.find((message) => message.type === 'user')
    const signature = JSON.stringify(messages)
    if (!firstQuestion || signature === lastSavedMessagesRef.current) return
    lastSavedMessagesRef.current = signature
    onMessagesChange(messages, firstQuestion.content)
  }, [messages, onMessagesChange])

  useEffect(() => {
    const textarea = textareaRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, 180)}px`
  }, [input])

  const addMessage = (message: Omit<StoredChatMessage, 'id' | 'timestamp'>) =>
    setMessages((current) => [
      ...current,
      { ...message, id: `${Date.now()}-${message.type}`, timestamp: new Date().toISOString() },
    ])

  const ask = useCallback(async (question: string, sources: UploadedSource[]) => {
    setIsLoading(true)
    try {
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: question, documentIds: sources.map((source) => source.documentId) }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.error)
      addMessage({ type: 'assistant', content: data.answer, citations: toCitations(data.sources, sources) })
    } catch (error) {
      const reason = error instanceof Error ? error.message : ''
      addMessage({ type: 'assistant', content: `Sorry, I could not answer that. ${reason}`.trim(), isError: true })
    } finally {
      setIsLoading(false)
    }
  }, [])

  const askAgent = useCallback(async (question: string, sources: UploadedSource[]) => {
    setIsLoading(true)
    setLiveSteps([])
    const steps: AgentStep[] = []
    let answered = false
    try {
      const response = await fetch('/api/agent', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: question, documentIds: sources.map((source) => source.documentId) }),
      })
      if (!response.ok) throw new Error((await response.json()).error)
      await readEvents(response, (event) => {
        if (event.type === 'error') throw new Error(event.error)
        if (event.type === 'step') {
          steps.push({ tool: event.tool, title: event.title, detail: event.detail })
          setLiveSteps([...steps])
          return
        }
        answered = true
        addMessage({
          type: 'assistant',
          content: event.answer,
          citations: toCitations(event.sources, sources),
          steps,
          unverified: event.unverified,
        })
      })
      if (!answered) throw new Error('The connection closed before the answer was finished.')
    } catch (error) {
      const reason = error instanceof Error ? error.message : ''
      addMessage({ type: 'assistant', content: `Sorry, I could not answer that. ${reason}`.trim(), steps, isError: true })
    } finally {
      setLiveSteps(null)
      setIsLoading(false)
    }
  }, [])

  const answer = isAgent ? askAgent : ask

  useEffect(() => {
    if (queuedQuestion === null || processingSources.length > 0) return
    setQueuedQuestion(null)
    if (readySources.length > 0) {
      answer(queuedQuestion, readySources)
    } else {
      addMessage({ type: 'assistant', content: 'None of the selected files could be read. Choose another file and ask again.', isError: true })
    }
  }, [answer, processingSources.length, queuedQuestion, readySources])

  const send = (text: string) => {
    const question = text.trim()
    if (!question || isBusy) return
    if (readySources.length + processingSources.length === 0) {
      toast.info('Select at least one file to ask about')
      onOpenSources()
      return
    }
    addMessage({ type: 'user', content: question })
    setInput('')
    if (processingSources.length > 0) setQueuedQuestion(question)
    else answer(question, readySources)
  }

  const openCitation = (citations: Citation[] = [], page: number, label: string) => {
    const onPage = citations.filter((citation) => citation.page === page)
    const match = onPage.find((citation) => citation.labels.includes(label)) ?? onPage[0]
    if (match) onOpenCitation(match.documentId, match.page)
    else toast.info('That page is not in the saved sources for this answer')
  }

  return (
    <div className="flex h-full min-w-0 flex-col">
      <header className="flex h-16 shrink-0 items-center gap-2 border-b px-4 sm:px-6">
        {!isSourcesOpen && (
          <button type="button" onClick={onOpenSources} className="icon-button" aria-label="Show sources" title="Show sources">
            <PanelLeft className="h-[18px] w-[18px]" />
          </button>
        )}
        <p className="min-w-0 flex-1 truncate text-sm text-muted">{getSelectionLabel(selectedSources)}</p>
        <button type="button" onClick={onNewChat} className="icon-button" aria-label="New chat" title="New chat">
          <SquarePen className="h-[18px] w-[18px]" />
        </button>
        <Link href="/evals" className="icon-button" aria-label="Evaluation dashboard" title="Evaluation dashboard">
          <BarChart3 className="h-[18px] w-[18px]" />
        </Link>
        <ThemeToggle />
      </header>

      <div className="flex-1 overflow-y-auto px-4 py-8 sm:px-6">
        <div className="mx-auto flex max-w-3xl flex-col gap-8" aria-live="polite">
          {messages.length === 0 && (
            <div className="pt-[12vh]">
              <LogoMark animated className="mb-6 h-14 w-14" />
              <h1 className="text-balance font-serif text-4xl font-medium leading-tight sm:text-5xl">What would you like to verify?</h1>
              <p className="mt-4 max-w-xl leading-7 text-muted">
                Ask about the files you have selected. Answers cite the page they came from, so you can check them.
              </p>
              <div className="mt-8 flex flex-col divide-y border-y">
                {(isAgent ? agentSuggestions : suggestions).map((suggestion) => (
                  <button
                    key={suggestion}
                    type="button"
                    onClick={() => send(suggestion)}
                    className="py-3.5 text-left text-[0.95rem] transition-colors hover:text-accent"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((message) => (
            <motion.div
              key={message.id}
              ref={message.id === lastQuestionId ? lastQuestionRef : undefined}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.2 }}
              className={message.type === 'user' ? 'flex scroll-mt-8 justify-end' : undefined}
            >
              {message.type === 'user' ? (
                <p className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-accent px-4 py-2.5 leading-7 text-on-accent">
                  {message.content}
                </p>
              ) : (
                <article className="min-w-0">
                  {message.steps && message.steps.length > 0 && (
                    <details className="group mb-5 rounded-xl border bg-panel">
                      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-xl px-4 py-2.5 text-sm text-muted transition-colors hover:text-ink [&::-webkit-details-marker]:hidden">
                        <ChevronRight className="h-4 w-4 transition-transform group-open:rotate-90" />
                        Worked through {message.steps.length} {message.steps.length === 1 ? 'step' : 'steps'}
                      </summary>
                      <div className="border-t px-4 py-4"><AgentSteps steps={message.steps} /></div>
                    </details>
                  )}
                  {message.isError ? (
                    <p className="break-words rounded-xl border border-danger/40 bg-danger/5 px-4 py-3 text-danger">{message.content}</p>
                  ) : (
                    <AnswerMarkdown
                      content={message.content}
                      onCitationClick={(page, label) => openCitation(message.citations, page, label)}
                    />
                  )}

                  {message.unverified && message.unverified.length > 0 && (
                    <p className="mt-4 flex gap-2 rounded-lg bg-cite/10 px-3 py-2 text-sm text-cite">
                      <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />
                      <span className="min-w-0 break-words">Not found in your files, so check before using: {message.unverified.join(', ')}</span>
                    </p>
                  )}

                  {message.citations && message.citations.length > 0 && (
                    <div className="mt-5 flex flex-wrap items-center gap-2">
                      {message.citations.map((citation) => (
                        <button
                          key={`${citation.documentId}-${citation.page}`}
                          type="button"
                          onClick={() => onOpenCitation(citation.documentId, citation.page)}
                          className="inline-flex max-w-full items-center gap-2 rounded-lg border bg-panel px-2.5 py-1.5 text-xs text-muted transition-colors hover:border-accent hover:text-ink"
                        >
                          <FileText className="h-3.5 w-3.5 shrink-0" />
                          <span className="max-w-[14rem] truncate">{citation.name}</span>
                          <span className="shrink-0 font-semibold text-cite">p. {citation.page}</span>
                        </button>
                      ))}
                    </div>
                  )}
                  {/* Chats saved by earlier versions stored their sources as plain text */}
                  {message.sources?.map((source) => (
                    <p key={source} className="mt-2 break-words text-xs text-muted">{source}</p>
                  ))}

                  <div className="mt-2 flex items-center gap-1 text-xs text-muted">
                    <time dateTime={message.timestamp}>{formatTime(message.timestamp)}</time>
                    {!message.isError && <CopyButton text={message.content} />}
                  </div>
                </article>
              )}
            </motion.div>
          ))}

          {liveSteps && liveSteps.length > 0 && <AgentSteps steps={liveSteps} />}
          {isBusy && (
            <p className="flex items-center gap-3 text-sm text-muted" role="status">
              <Loader2 className="h-4 w-4 shrink-0 animate-spin text-accent" />
              {queuedQuestion !== null
                ? `Still reading ${getSelectionLabel(processingSources)}. Your question will be answered when it is ready.`
                : liveSteps
                  ? 'Working out the next step…'
                  : 'Searching your files. Questions that need every page can take a minute or two…'}
            </p>
          )}
          <div ref={messagesEndRef} />
        </div>
      </div>

      <div className="shrink-0 px-4 pb-5 sm:px-6">
        <form
          onSubmit={(event) => {
            event.preventDefault()
            send(input)
          }}
          className="mx-auto flex max-w-3xl items-end gap-2 rounded-2xl border bg-panel p-2 shadow-sm transition-colors focus-within:border-accent"
        >
          <button
            type="button"
            onClick={toggleAgent}
            aria-pressed={isAgent}
            disabled={isBusy}
            title="Agent mode searches in steps, reads charts and calculates. It takes longer."
            className={`mb-0.5 inline-flex h-9 shrink-0 items-center gap-2 rounded-lg border px-3 text-sm font-medium transition-colors disabled:opacity-60 ${isAgent ? 'border-accent bg-accent/10 text-accent' : 'text-muted hover:text-ink'}`}
          >
            <ListTree className="h-4 w-4" />
            Agent
          </button>
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault()
                send(input)
              }
            }}
            placeholder={isAgent ? 'Ask something that takes a few steps' : 'Ask about your documents'}
            aria-label="Your question"
            maxLength={isDemo ? 500 : undefined}
            className="min-w-0 flex-1 resize-none bg-transparent pl-1 py-2 leading-6 text-ink placeholder:text-muted focus-visible:ring-0 focus-visible:ring-offset-0"
            rows={1}
          />
          <button
            type="submit"
            disabled={!input.trim() || isBusy}
            aria-label="Send question"
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent text-on-accent transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:bg-raised disabled:text-muted"
          >
            <ArrowUp className="h-[18px] w-[18px]" />
          </button>
        </form>
      </div>
    </div>
  )
}
