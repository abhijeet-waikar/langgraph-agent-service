import { parseSSEStream, type SSEEvent } from './sse'
import type { CheckpointStep, ThreadState, ThreadSummary } from './types'

const BASE = '/api'

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message)
  }
}

async function asJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }))
    throw new ApiError(body.detail ?? res.statusText, res.status)
  }
  return res.json() as Promise<T>
}

export async function createThread(): Promise<{ thread_id: string }> {
  const res = await fetch(`${BASE}/threads`, { method: 'POST' })
  return asJson(res)
}

export async function listThreads(): Promise<ThreadSummary[]> {
  const res = await fetch(`${BASE}/threads`)
  return asJson(res)
}

export async function getThreadState(threadId: string): Promise<ThreadState> {
  const res = await fetch(`${BASE}/threads/${threadId}/state`)
  return asJson(res)
}

export async function getHistory(threadId: string): Promise<CheckpointStep[]> {
  const res = await fetch(`${BASE}/threads/${threadId}/history`)
  return asJson(res)
}

export async function createDocument(title: string, text: string): Promise<{ id: number; title: string }> {
  const res = await fetch(`${BASE}/documents`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ title, text }),
  })
  return asJson(res)
}

async function streamPost(path: string, body: unknown): Promise<AsyncGenerator<SSEEvent>> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const payload = await res.json().catch(() => ({ detail: res.statusText }))
    throw new ApiError(payload.detail ?? res.statusText, res.status)
  }
  return parseSSEStream(res)
}

export function streamMessage(threadId: string, content: string): Promise<AsyncGenerator<SSEEvent>> {
  return streamPost(`/threads/${threadId}/messages`, { content })
}

export function streamApprove(threadId: string, approved: boolean): Promise<AsyncGenerator<SSEEvent>> {
  return streamPost(`/threads/${threadId}/approve`, { approved })
}
