'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import { X } from 'lucide-react'
import { toast } from 'sonner'
import ChatInterface from '@/components/ChatInterface'
import SourcesPanel from '@/components/SourcesPanel'
import type { AgentStep } from '@/components/AgentSteps'
import { demoSources, isDemo } from '@/lib/demo'

export interface UploadedSource {
  id: string
  name: string
  size: number
  status: 'completed' | 'uploading' | 'failed'
  uploadedAt: string
  previewUrl?: string
  documentId?: string
  error?: string
}

export interface Citation {
  documentId: string
  name: string
  page: number
  labels: string[]
}

export interface StoredChatMessage {
  id: string
  type: 'user' | 'assistant'
  content: string
  timestamp: string
  citations?: Citation[]
  sources?: string[]
  // Set when agent mode wrote the answer
  steps?: AgentStep[]
  unverified?: string[]
  isError?: boolean
}

export interface ChatHistoryItem {
  id: string
  title: string
  preview: string
  createdAt: string
  updatedAt: string
  messages: StoredChatMessage[]
}

const defaultSources: UploadedSource[] = isDemo ? demoSources : [
  {
    id: 'default-ael-earnings-presentation',
    name: 'AEL_Earnings_Presentation_Q2-FY26_copy.pdf',
    size: 2523226,
    status: 'completed',
    uploadedAt: 'Default document',
    previewUrl: '/api/preview/default-ael-earnings-presentation',
    documentId: 'AEL_Earnings_Presentation_Q2-FY26_copy',
  },
]

const CHAT_HISTORY_STORAGE_KEY = 'powermind-chat-history'
const emptyChatMessages: StoredChatMessage[] = []

export default function Home() {
  const [sources, setSources] = useState<UploadedSource[]>(defaultSources)
  const [selectedSourceIds, setSelectedSourceIds] = useState<string[]>([defaultSources[0].id])
  const [chatHistory, setChatHistory] = useState<ChatHistoryItem[]>([])
  const [activeChatId, setActiveChatId] = useState<string | null>(null)
  const [chatDraftKey, setChatDraftKey] = useState(0)
  const [isSourcesOpen, setIsSourcesOpen] = useState(true)
  const [sourcesWidth, setSourcesWidth] = useState(340)
  const [isResizingSources, setIsResizingSources] = useState(false)
  const [previewSource, setPreviewSource] = useState<UploadedSource | null>(null)
  const [previewPage, setPreviewPage] = useState(1)
  const [previewWidth, setPreviewWidth] = useState(480)
  const [isResizingPreview, setIsResizingPreview] = useState(false)

  const selectedSources = useMemo(
    () => sources.filter((source) => selectedSourceIds.includes(source.id)),
    [selectedSourceIds, sources]
  )

  useEffect(() => {
    // Phones start on the chat; the sources open over it
    if (window.innerWidth < 768) setIsSourcesOpen(false)
  }, [])

  useEffect(() => {
    // The demo's backend sleeps when idle, so wake it while the visitor is reading
    if (isDemo) fetch('/api/wake').catch(() => null)
  }, [])

  const closeSourcesOnPhone = () => {
    if (window.innerWidth < 768) setIsSourcesOpen(false)
  }

  const openPreview = (source: UploadedSource, page = 1) => {
    setPreviewSource(source)
    setPreviewPage(page)
    closeSourcesOnPhone()
  }

  const openCitation = (documentId: string, page: number) => {
    const source = sources.find((item) => item.documentId === documentId)
    if (source) openPreview(source, page)
    else toast.info('That file is no longer in your sources')
  }

  const activeChat = useMemo(
    () => chatHistory.find((chat) => chat.id === activeChatId) ?? null,
    [activeChatId, chatHistory]
  )

  useEffect(() => {
    try {
      const storedHistory = window.localStorage.getItem(CHAT_HISTORY_STORAGE_KEY)
      if (!storedHistory) return

      const parsedHistory = JSON.parse(storedHistory) as ChatHistoryItem[]
      setChatHistory(parsedHistory)
      setActiveChatId(parsedHistory[0]?.id ?? null)
    } catch {
      setChatHistory([])
    }
  }, [])

  useEffect(() => {
    window.localStorage.setItem(CHAT_HISTORY_STORAGE_KEY, JSON.stringify(chatHistory))
  }, [chatHistory])

  const handleChatMessagesChange = useCallback((messages: StoredChatMessage[], titleHint: string) => {
    const userMessages = messages.filter((message) => message.type === 'user')
    if (userMessages.length === 0) return

    const now = new Date().toISOString()
    const nextChatId = activeChatId ?? `chat-${Date.now()}`
    const title = titleHint.trim().slice(0, 60) || 'New chat'
    const preview = [...messages].reverse().find((message) => message.type === 'assistant')?.content || title

    setChatHistory((currentHistory) => {
      const nextItem: ChatHistoryItem = {
        id: nextChatId,
        title,
        preview: preview.slice(0, 90),
        createdAt: currentHistory.find((chat) => chat.id === nextChatId)?.createdAt ?? now,
        updatedAt: now,
        messages,
      }

      const withoutCurrent = currentHistory.filter((chat) => chat.id !== nextChatId)
      return [nextItem, ...withoutCurrent]
    })

    if (!activeChatId) {
      setActiveChatId(nextChatId)
    }
  }, [activeChatId])

  const startNewChat = () => {
    setActiveChatId(null)
    setChatDraftKey((currentKey) => currentKey + 1)
  }

  const selectChat = (chatId: string) => {
    setActiveChatId(chatId)
    setChatDraftKey((currentKey) => currentKey + 1)
    closeSourcesOnPhone()
  }

  const deleteChat = (chatId: string) => {
    setChatHistory((currentHistory) => currentHistory.filter((chat) => chat.id !== chatId))
    if (activeChatId === chatId) {
      startNewChat()
    }
  }

  useEffect(() => {
    if (!isResizingSources) return

    const handleMouseMove = (event: MouseEvent) => {
      setSourcesWidth(Math.min(520, Math.max(280, event.clientX)))
    }

    const handleMouseUp = () => {
      setIsResizingSources(false)
    }

    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
    window.addEventListener('mousemove', handleMouseMove)
    window.addEventListener('mouseup', handleMouseUp)

    return () => {
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
    }
  }, [isResizingSources])

  useEffect(() => {
    if (!isResizingPreview) return

    const handleMouseMove = (event: MouseEvent) => {
      const nextWidth = window.innerWidth - event.clientX
      setPreviewWidth(Math.min(760, Math.max(360, nextWidth)))
    }

    const handleMouseUp = () => {
      setIsResizingPreview(false)
    }

    window.addEventListener('mousemove', handleMouseMove)
    window.addEventListener('mouseup', handleMouseUp)

    return () => {
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
    }
  }, [isResizingPreview])

  useEffect(() => {
    if (previewSource) {
      setPreviewWidth((currentWidth) => Math.min(760, Math.max(360, currentWidth)))
    }
  }, [previewSource])

  const isResizing = isResizingSources || isResizingPreview

  return (
    <div className="flex h-dvh overflow-hidden">
      {isSourcesOpen && (
        <button
          type="button"
          aria-label="Close sources"
          onClick={() => setIsSourcesOpen(false)}
          className="fixed inset-0 z-20 bg-black/50 md:hidden"
        />
      )}
      {/* Hidden rather than unmounted, so uploads keep being tracked */}
      <aside
        className={`${isSourcesOpen ? 'block' : 'hidden'} fixed inset-y-0 left-0 z-30 max-w-[88vw] shrink-0 border-r md:relative md:z-auto`}
        style={{ width: `${sourcesWidth}px` }}
      >
        <SourcesPanel
          sources={sources}
          onSourcesChange={setSources}
          selectedSourceIds={selectedSourceIds}
          onSelectedSourceIdsChange={setSelectedSourceIds}
          onPreviewSource={openPreview}
          chatHistory={chatHistory}
          activeChatId={activeChatId}
          onSelectChat={selectChat}
          onDeleteChat={deleteChat}
          onClose={() => setIsSourcesOpen(false)}
        />
        <div
          onMouseDown={() => setIsResizingSources(true)}
          className="absolute -right-0.5 top-0 z-10 hidden h-full w-1 cursor-col-resize transition-colors hover:bg-accent md:block"
        />
      </aside>

      <main className="min-w-0 flex-1">
        <ChatInterface
          key={chatDraftKey}
          selectedSources={selectedSources}
          initialMessages={activeChat?.messages ?? emptyChatMessages}
          isSourcesOpen={isSourcesOpen}
          onOpenSources={() => setIsSourcesOpen(true)}
          onOpenCitation={openCitation}
          onNewChat={startNewChat}
          onMessagesChange={handleChatMessagesChange}
        />
      </main>

      {previewSource && (
        <aside
          className="fixed inset-0 z-30 flex flex-col bg-panel lg:relative lg:inset-auto lg:z-auto lg:w-[var(--preview-width)] lg:shrink-0 lg:border-l"
          style={{ '--preview-width': `${previewWidth}px` } as React.CSSProperties}
        >
          <div
            onMouseDown={() => setIsResizingPreview(true)}
            className="absolute -left-0.5 top-0 z-10 hidden h-full w-1 cursor-col-resize transition-colors hover:bg-accent lg:block"
          />
          <div className="flex h-16 shrink-0 items-center gap-3 border-b px-5">
            <p className="min-w-0 flex-1 truncate text-sm font-medium" title={previewSource.name}>{previewSource.name}</p>
            <button type="button" onClick={() => setPreviewSource(null)} className="icon-button" aria-label="Close preview" title="Close preview">
              <X className="h-[18px] w-[18px]" />
            </button>
          </div>
          {/* The key reloads the PDF viewer, which only reads #page when it opens */}
          <iframe
            key={`${previewSource.id}-${previewPage}`}
            title={previewSource.name}
            src={`${previewSource.previewUrl ?? `/api/preview/${previewSource.id}`}#page=${previewPage}`}
            className={`w-full flex-1 bg-white ${isResizing ? 'pointer-events-none' : ''}`}
          />
        </aside>
      )}
    </div>
  )
}
