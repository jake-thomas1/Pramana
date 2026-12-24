'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertCircle, Check, Eye, FilePlus2, Loader2, PanelLeftClose, Search, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import Logo from '@/components/Logo'
import { isDemo } from '@/lib/demo'
import type { ChatHistoryItem, UploadedSource } from '@/app/page'

interface SourcesPanelProps {
  sources: UploadedSource[]
  onSourcesChange: React.Dispatch<React.SetStateAction<UploadedSource[]>>
  selectedSourceIds: string[]
  onSelectedSourceIdsChange: React.Dispatch<React.SetStateAction<string[]>>
  onPreviewSource: (source: UploadedSource) => void
  chatHistory: ChatHistoryItem[]
  activeChatId: string | null
  onSelectChat: (chatId: string) => void
  onDeleteChat: (chatId: string) => void
  onClose: () => void
}

const formatFileSize = (bytes: number): string => {
  if (bytes === 0) return '0 KB'
  return bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

const formatChatTime = (value: string) =>
  new Date(value).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

// Removing a source only hides it here; the ingested document stays on the backend.
const HIDDEN_SOURCES_STORAGE_KEY = 'powermind-hidden-sources'

const readHiddenSourceIds = (): string[] => {
  try {
    return JSON.parse(window.localStorage.getItem(HIDDEN_SOURCES_STORAGE_KEY) ?? '[]')
  } catch {
    return []
  }
}

const POLL_INTERVAL_MS = 3000
const ACCEPTED_FILE = /\.(pdf|txt|docx)$/i

export default function SourcesPanel({
  sources,
  onSourcesChange,
  selectedSourceIds,
  onSelectedSourceIdsChange,
  onPreviewSource,
  chatHistory,
  activeChatId,
  onSelectChat,
  onDeleteChat,
  onClose,
}: SourcesPanelProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [searchTerm, setSearchTerm] = useState('')
  const [isDragging, setIsDragging] = useState(false)

  const term = searchTerm.trim().toLowerCase()
  const visibleSources = sources.filter((source) => source.name.toLowerCase().includes(term))
  const selectedCount = sources.filter((source) => selectedSourceIds.includes(source.id)).length
  const allVisibleSelected =
    visibleSources.length > 0 && visibleSources.every((source) => selectedSourceIds.includes(source.id))

  const refreshSources = useCallback(async () => {
    if (isDemo) return
    const response = await fetch('/api/upload').catch(() => null)
    if (!response?.ok) return

    const hidden = readHiddenSourceIds()
    const uploaded = ((await response.json()) as UploadedSource[]).filter((source) => !hidden.includes(source.id))
    const uploadedIds = new Set(uploaded.map((source) => source.id))
    onSourcesChange((current) => [...current.filter((source) => !uploadedIds.has(source.id)), ...uploaded])
  }, [onSourcesChange])

  useEffect(() => {
    refreshSources()
  }, [refreshSources])

  const isIngesting = sources.some((source) => source.status === 'uploading')
  useEffect(() => {
    if (!isIngesting) return
    const timer = window.setInterval(refreshSources, POLL_INTERVAL_MS)
    return () => window.clearInterval(timer)
  }, [isIngesting, refreshSources])

  // Tell the user when a file they are waiting for finishes
  const previousStatuses = useRef(new Map<string, UploadedSource['status']>())
  useEffect(() => {
    sources.forEach((source) => {
      if (previousStatuses.current.get(source.id) === 'uploading') {
        if (source.status === 'completed') toast.success(`${source.name} is ready`)
        if (source.status === 'failed') toast.error(`${source.name} could not be read`)
      }
    })
    previousStatuses.current = new Map(sources.map((source) => [source.id, source.status]))
  }, [sources])

  const uploadFile = async (file: File) => {
    const temporaryId = `${file.name}-${Date.now()}-${Math.random()}`
    onSourcesChange((current) => [
      ...current,
      {
        id: temporaryId,
        name: file.name,
        size: file.size,
        status: 'uploading',
        uploadedAt: new Date().toLocaleDateString(),
        previewUrl: URL.createObjectURL(file),
      },
    ])
    // Questions are normally about the file just added, so stop including the sample document
    onSelectedSourceIdsChange((current) => [...current.filter((id) => !id.startsWith('default-')), temporaryId])

    try {
      const body = new FormData()
      body.append('file', file)
      const response = await fetch('/api/upload', { method: 'POST', body })
      const data = await response.json()
      if (!response.ok) throw new Error(data.error)

      const saved = data as UploadedSource
      // A poll may already have added the saved entry, so drop both before adding it
      onSourcesChange((current) => [
        ...current.filter((source) => source.id !== temporaryId && source.id !== saved.id),
        saved,
      ])
      onSelectedSourceIdsChange((current) => current.map((id) => (id === temporaryId ? saved.id : id)))
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Upload failed'
      onSourcesChange((current) =>
        current.map((source) => (source.id === temporaryId ? { ...source, status: 'failed', error: message } : source))
      )
    }
  }

  const addFiles = (files: FileList | null) => {
    if (isDemo) return
    Array.from(files ?? []).forEach((file) => {
      if (ACCEPTED_FILE.test(file.name)) uploadFile(file)
      else toast.error(`${file.name} is not a PDF, DOCX or TXT file`)
    })
  }

  const removeSource = (id: string) => {
    window.localStorage.setItem(HIDDEN_SOURCES_STORAGE_KEY, JSON.stringify([...readHiddenSourceIds(), id]))
    onSelectedSourceIdsChange((current) => current.filter((sourceId) => sourceId !== id))
    onSourcesChange((current) => current.filter((source) => source.id !== id))
  }

  const toggleSource = (id: string) =>
    onSelectedSourceIdsChange((current) =>
      current.includes(id) ? current.filter((sourceId) => sourceId !== id) : [...current, id]
    )

  const toggleAllVisible = () => {
    const visibleIds = visibleSources.map((source) => source.id)
    onSelectedSourceIdsChange((current) =>
      allVisibleSelected
        ? current.filter((id) => !visibleIds.includes(id))
        : Array.from(new Set([...current, ...visibleIds]))
    )
  }

  return (
    <div
      className="flex h-full min-w-0 flex-col bg-panel"
      onDragOver={(event) => {
        event.preventDefault()
        if (!isDemo) setIsDragging(true)
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node)) setIsDragging(false)
      }}
      onDrop={(event) => {
        event.preventDefault()
        setIsDragging(false)
        addFiles(event.dataTransfer.files)
      }}
    >
      <div className="flex h-16 shrink-0 items-center justify-between border-b px-5">
        <Logo />
        <button type="button" onClick={onClose} className="icon-button" aria-label="Hide sources" title="Hide sources">
          <PanelLeftClose className="h-[18px] w-[18px]" />
        </button>
      </div>

      <div className="space-y-3 p-4">
        {isDemo ? (
          <p className="rounded-xl bg-accent/10 px-4 py-3 text-sm leading-6">
            <span className="font-semibold">Public demo.</span> Ask about these three company reports. Uploads are off and
            questions per day are limited. Questions go to NVIDIA and Google AI, so leave out anything private.
          </p>
        ) : (
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className={`flex w-full items-center justify-center gap-2 rounded-xl border border-dashed border-muted/50 px-4 py-4 text-sm font-semibold transition-colors ${
            isDragging ? 'border-accent bg-accent/10 text-accent' : 'hover:border-accent hover:text-accent'
          }`}
        >
          <FilePlus2 className="h-[18px] w-[18px]" />
          {isDragging ? 'Drop to add' : 'Add or drop files'}
        </button>
        )}
        <input
          ref={inputRef}
          type="file"
          multiple
          className="hidden"
          accept=".pdf,.txt,.docx"
          onChange={(event) => {
            addFiles(event.target.files)
            event.target.value = ''
          }}
        />
        <label className="flex items-center gap-2 rounded-xl bg-raised px-3 py-2 text-sm">
          <Search className="h-4 w-4 shrink-0 text-muted" />
          <input
            value={searchTerm}
            onChange={(event) => setSearchTerm(event.target.value)}
            placeholder="Find a file"
            aria-label="Find a file"
            className="w-full bg-transparent placeholder:text-muted focus-visible:ring-0 focus-visible:ring-offset-0"
          />
        </label>
      </div>

      <div className="flex-1 overflow-y-auto px-3 pb-5">
        <div className="flex items-center justify-between px-2 pb-2 text-sm">
          <h2 className="font-semibold">Sources <span className="font-normal text-muted">({selectedCount} selected)</span></h2>
          {visibleSources.length > 0 && (
            <button type="button" onClick={toggleAllVisible} className="rounded text-muted transition-colors hover:text-ink">
              {allVisibleSelected ? 'Clear' : 'Select all'}
            </button>
          )}
        </div>

        {visibleSources.length === 0 && (
          <p className="px-2 py-4 text-sm leading-6 text-muted">
            {term ? 'No files match that name.' : 'Add a PDF, DOCX or TXT file to start asking questions.'}
          </p>
        )}

        <ul className="space-y-1">
          {visibleSources.map((source) => {
            const isSelected = selectedSourceIds.includes(source.id)
            return (
              <li
                key={source.id}
                className={`group flex items-start gap-1 rounded-xl p-1 transition-colors ${isSelected ? 'bg-accent/10' : 'hover:bg-raised'}`}
              >
                <button
                  type="button"
                  role="checkbox"
                  aria-checked={isSelected}
                  onClick={() => toggleSource(source.id)}
                  className="flex min-w-0 flex-1 items-start gap-3 rounded-lg p-2 text-left"
                >
                  <span
                    className={`mt-0.5 flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-[5px] border ${
                      isSelected ? 'border-accent bg-accent text-on-accent' : 'border-muted'
                    }`}
                  >
                    {isSelected && <Check className="h-3 w-3" strokeWidth={3} />}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium" title={source.name}>{source.name}</span>
                    {source.status === 'completed' && (
                      <span className="mt-0.5 block text-xs text-muted">{formatFileSize(source.size)} · {source.uploadedAt}</span>
                    )}
                    {source.status === 'uploading' && (
                      <span className="mt-0.5 flex items-center gap-1.5 text-xs text-accent">
                        <Loader2 className="h-3 w-3 animate-spin" /> Reading, this can take a few minutes
                      </span>
                    )}
                    {source.status === 'failed' && (
                      <span className="mt-0.5 flex items-start gap-1.5 break-words text-xs text-danger">
                        <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
                        <span className="line-clamp-3 min-w-0">{source.error ?? 'This file could not be read'}</span>
                      </span>
                    )}
                  </span>
                </button>
                <span className="flex shrink-0 pt-1">
                  <button type="button" onClick={() => onPreviewSource(source)} className="icon-button h-7 w-7" aria-label={`Preview ${source.name}`} title="Preview">
                    <Eye className="h-3.5 w-3.5" />
                  </button>
                  {!isDemo && <button type="button" onClick={() => removeSource(source.id)} className="icon-button h-7 w-7 hover:text-danger" aria-label={`Remove ${source.name} from the list`} title="Remove from list">
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>}
                </span>
              </li>
            )
          })}
        </ul>

        <h2 className="px-2 pb-2 pt-7 text-sm font-semibold">Chats</h2>
        {chatHistory.length === 0 && <p className="px-2 text-sm leading-6 text-muted">Your questions will be saved here.</p>}
        <ul className="space-y-1">
          {chatHistory.map((chat) => (
            <li
              key={chat.id}
              className={`flex items-center rounded-xl transition-colors ${activeChatId === chat.id ? 'bg-raised' : 'hover:bg-raised'}`}
            >
              <button
                type="button"
                onClick={() => onSelectChat(chat.id)}
                aria-current={activeChatId === chat.id || undefined}
                className="min-w-0 flex-1 rounded-xl px-3 py-2 text-left"
              >
                <span className="block truncate text-sm">{chat.title}</span>
                <span className="block text-xs text-muted">{formatChatTime(chat.updatedAt)}</span>
              </button>
              <button type="button" onClick={() => onDeleteChat(chat.id)} className="icon-button mr-1 h-7 w-7 hover:text-danger" aria-label={`Delete chat ${chat.title}`} title="Delete chat">
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
