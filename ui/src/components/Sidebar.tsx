import { timeAgo } from '../lib/time'
import type { ThreadSummary } from '../lib/types'

interface Props {
  threads: ThreadSummary[]
  activeThreadId: string | null
  onSelect: (threadId: string) => void
  onNewConversation: () => void
  onToggleDocumentForm: () => void
}

export function Sidebar({ threads, activeThreadId, onSelect, onNewConversation, onToggleDocumentForm }: Props) {
  return (
    <aside className="flex h-full w-72 shrink-0 flex-col border-r border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-900">
      <div className="p-3">
        <button
          type="button"
          onClick={onNewConversation}
          className="w-full rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700"
        >
          + New conversation
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-2">
        {threads.length === 0 && (
          <p className="px-2 py-4 text-center text-sm text-slate-400">No conversations yet</p>
        )}
        {threads.map((t) => (
          <button
            key={t.thread_id}
            type="button"
            onClick={() => onSelect(t.thread_id)}
            className={`mb-1 w-full rounded-lg px-3 py-2 text-left text-sm transition-colors ${
              t.thread_id === activeThreadId
                ? 'bg-indigo-100 text-indigo-900 dark:bg-indigo-900 dark:text-indigo-100'
                : 'text-slate-700 hover:bg-slate-200 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            <div className="truncate font-medium">{t.preview ?? 'New conversation'}</div>
            <div className="text-xs text-slate-400">{timeAgo(t.last_activity)}</div>
          </button>
        ))}
      </nav>

      <div className="border-t border-slate-200 p-3 dark:border-slate-800">
        <button
          type="button"
          onClick={onToggleDocumentForm}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          + Add to knowledge base
        </button>
      </div>
    </aside>
  )
}
