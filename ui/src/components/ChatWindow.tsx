import { useEffect, useRef, useState } from 'react'
import { ApiError, getThreadState, streamApprove, streamMessage } from '../lib/api'
import type { SSEEvent } from '../lib/sse'
import type { ChatMessage, InterruptPayload } from '../lib/types'
import { ApprovalCard } from './ApprovalCard'
import { MessageBubble } from './MessageBubble'

interface Props {
  threadId: string | null
  onActivity: () => void
}

export function ChatWindow({ threadId, onActivity }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [pendingInterrupt, setPendingInterrupt] = useState<InterruptPayload | null>(null)
  const [isStreaming, setIsStreaming] = useState(false)
  const [input, setInput] = useState('')
  const [error, setError] = useState<string | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  // Hydrate from the backend whenever the active thread changes - this is
  // what makes a refresh (or switching threads and back) not lose anything:
  // the browser never held the source of truth, Postgres did.
  useEffect(() => {
    setError(null)
    if (!threadId) {
      setMessages([])
      setPendingInterrupt(null)
      return
    }
    let cancelled = false
    getThreadState(threadId).then((state) => {
      if (cancelled) return
      setMessages(state.messages)
      setPendingInterrupt(state.pending_interrupt)
    })
    return () => {
      cancelled = true
    }
  }, [threadId])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, pendingInterrupt])

  async function consume(stream: AsyncGenerator<SSEEvent>) {
    for await (const evt of stream) {
      if (evt.event === 'message') {
        setMessages((prev) => [...prev, JSON.parse(evt.data) as ChatMessage])
      } else if (evt.event === 'interrupt') {
        setPendingInterrupt(JSON.parse(evt.data) as InterruptPayload)
      } else if (evt.event === 'done') {
        setPendingInterrupt(null)
      }
    }
  }

  async function runStream(factory: () => Promise<AsyncGenerator<SSEEvent>>) {
    setError(null)
    setIsStreaming(true)
    try {
      await consume(await factory())
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong talking to the agent.')
    } finally {
      setIsStreaming(false)
      onActivity()
    }
  }

  function handleSend(e: React.FormEvent) {
    e.preventDefault()
    if (!threadId || !input.trim() || isStreaming) return
    const content = input
    setInput('')
    // Not appended optimistically: the backend's stream echoes the human
    // message back as its first "message" event (it's part of the graph's
    // state, same as everything else), so adding it here too would duplicate it.
    void runStream(() => streamMessage(threadId, content))
  }

  function handleApprove(approved: boolean) {
    if (!threadId) return
    void runStream(() => streamApprove(threadId, approved))
  }

  if (!threadId) {
    return (
      <div className="flex flex-1 items-center justify-center text-slate-400">
        Select a conversation, or start a new one.
      </div>
    )
  }

  return (
    <div className="flex flex-1 flex-col">
      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {messages.length === 0 && !isStreaming && (
          <p className="text-center text-sm text-slate-400">
            Try: "How long is the electronics warranty?" or "Please issue a refund for order 123."
          </p>
        )}
        {messages.map((m, i) => (
          <MessageBubble key={i} message={m} />
        ))}
        {pendingInterrupt && (
          <ApprovalCard interrupt={pendingInterrupt} onDecide={handleApprove} disabled={isStreaming} />
        )}
        {isStreaming && !pendingInterrupt && (
          <p className="text-sm text-slate-400">Thinking…</p>
        )}
        {error && <p className="text-sm text-rose-600">{error}</p>}
        <div ref={bottomRef} />
      </div>

      <form
        onSubmit={handleSend}
        className="flex gap-2 border-t border-slate-200 p-3 dark:border-slate-800"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={isStreaming || !!pendingInterrupt}
          placeholder={pendingInterrupt ? 'Waiting for your approval above…' : 'Message the agent…'}
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:disabled:bg-slate-900"
        />
        <button
          type="submit"
          disabled={isStreaming || !!pendingInterrupt || !input.trim()}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </div>
  )
}
