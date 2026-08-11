import { useCallback, useEffect, useState } from 'react'
import { ChatWindow } from './components/ChatWindow'
import { DocumentForm } from './components/DocumentForm'
import { Sidebar } from './components/Sidebar'
import { createThread, listThreads } from './lib/api'
import type { ThreadSummary } from './lib/types'

function App() {
  const [threads, setThreads] = useState<ThreadSummary[]>([])
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null)
  const [showDocumentForm, setShowDocumentForm] = useState(false)

  const refreshThreads = useCallback(async () => {
    const list = await listThreads()
    setThreads(list)
    return list
  }, [])

  // On load: show the most recently active conversation, if any exist.
  // There's no separate "last opened thread" to restore from localStorage -
  // the most recently *active* thread already is that, since sending a
  // message is what bumps a thread's position in this list.
  useEffect(() => {
    refreshThreads().then((list) => {
      if (list.length > 0) setActiveThreadId(list[0].thread_id)
    })
  }, [refreshThreads])

  async function handleNewConversation() {
    const { thread_id } = await createThread()
    setActiveThreadId(thread_id)
    // Not added to `threads` yet: the checkpointer has no row for it until
    // the first message is sent, so it wouldn't show up in a re-fetch anyway.
  }

  return (
    <div className="flex h-full">
      <Sidebar
        threads={threads}
        activeThreadId={activeThreadId}
        onSelect={setActiveThreadId}
        onNewConversation={handleNewConversation}
        onToggleDocumentForm={() => setShowDocumentForm(true)}
      />

      <main className="relative flex flex-1 flex-col">
        <header className="border-b border-slate-200 px-4 py-3 dark:border-slate-800">
          <h1 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            LangGraph Agent
          </h1>
          <p className="text-xs text-slate-400">
            Tool calling · RAG retrieval · human-in-the-loop approval
          </p>
        </header>

        <ChatWindow threadId={activeThreadId} onActivity={refreshThreads} />

        {showDocumentForm && <DocumentForm onClose={() => setShowDocumentForm(false)} />}
      </main>
    </div>
  )
}

export default App
