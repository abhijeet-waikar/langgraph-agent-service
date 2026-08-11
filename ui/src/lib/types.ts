// Mirrors app/models/schemas.py on the backend - kept as plain types (not
// generated) since the surface is small and stable enough that hand-syncing
// beats adding a codegen step for a project this size.

export interface ToolCall {
  name: string
  args: Record<string, unknown>
}

export interface ChatMessage {
  type: 'human' | 'ai' | 'tool' | 'system'
  content: string
  tool_calls?: ToolCall[]
  tool_call_id?: string
}

export interface InterruptPayload {
  action: string
  details: string
}

export interface ThreadSummary {
  thread_id: string
  last_activity: string
  preview: string | null
}

export interface ThreadState {
  thread_id: string
  messages: ChatMessage[]
  pending_interrupt: InterruptPayload | null
}

export interface CheckpointStep {
  step: number
  next: string[]
  messages: ChatMessage[]
}
