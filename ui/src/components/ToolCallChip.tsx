import type { ToolCall } from '../lib/types'

export function ToolCallChip({ toolCall }: { toolCall: ToolCall }) {
  return (
    <div className="inline-flex max-w-full items-start gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1.5 font-mono text-xs text-indigo-800 dark:border-indigo-900 dark:bg-indigo-950 dark:text-indigo-300">
      <span aria-hidden>🔧</span>
      <span className="truncate">
        {toolCall.name}({JSON.stringify(toolCall.args)})
      </span>
    </div>
  )
}
