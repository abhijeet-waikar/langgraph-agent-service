export interface SSEEvent {
  event: string
  data: string
}

/**
 * Parses a Server-Sent Events stream from a fetch Response.
 *
 * The browser's built-in EventSource can only do GET requests with no body,
 * so it's a non-starter for POST /threads/{id}/messages. This reads the
 * response body as a raw byte stream instead and does the SSE framing
 * (blank-line-delimited blocks, `event:`/`data:` lines, `:`-prefixed comments
 * as keep-alive pings) by hand - the same parsing shape as the Python
 * `_parse_sse` test helper on the backend, just in TypeScript.
 *
 * Over a real HTTP connection sse-starlette emits CRLF (`\r\n`) line endings,
 * not bare `\n` - the Python test helper this was modeled on already
 * normalizes this for the same reason (see its comment). Normalizing before
 * framing means the rest of this function doesn't need to care which one
 * it's looking at.
 */
export async function* parseSSEStream(response: Response): AsyncGenerator<SSEEvent> {
  if (!response.body) return
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')

      let separatorIndex: number
      while ((separatorIndex = buffer.indexOf('\n\n')) !== -1) {
        const rawEvent = buffer.slice(0, separatorIndex)
        buffer = buffer.slice(separatorIndex + 2)
        if (!rawEvent.trim() || rawEvent.startsWith(':')) continue // skip pings/comments

        let eventType = 'message'
        let data: string | null = null
        for (const line of rawEvent.split('\n')) {
          if (line.startsWith('event:')) eventType = line.slice(6).trim()
          else if (line.startsWith('data:')) data = line.slice(5).trim()
        }
        if (data !== null) yield { event: eventType, data }
      }
    }
  } finally {
    reader.releaseLock()
  }
}
