import type { ChatMessage } from '../lib/types'
import { ToolCallChip } from './ToolCallChip'

export function MessageBubble({ message }: { message: ChatMessage }) {
  if (message.type === 'human') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[75%] rounded-2xl rounded-br-sm bg-indigo-600 px-4 py-2 text-white">
          {message.content}
        </div>
      </div>
    )
  }

  if (message.type === 'tool') {
    return (
      <div className="flex justify-start">
        <div className="max-w-[75%] rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-xs text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
          <span className="font-semibold text-slate-400 dark:text-slate-500">tool result</span>{' '}
          {message.content}
        </div>
      </div>
    )
  }

  // ai message: might carry tool_calls with no content, or content with no tool_calls
  return (
    <div className="flex flex-col items-start gap-1.5">
      {message.tool_calls?.map((tc, i) => <ToolCallChip key={i} toolCall={tc} />)}
      {message.content && (
        <div className="max-w-[75%] rounded-2xl rounded-bl-sm bg-slate-100 px-4 py-2 text-slate-900 dark:bg-slate-800 dark:text-slate-100">
          {message.content}
        </div>
      )}
    </div>
  )
}
