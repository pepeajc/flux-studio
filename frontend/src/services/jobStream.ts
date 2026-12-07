/**
 * Minimal EventSource wrapper for following a job's SSE stream, so stores and tests
 * can swap the transport. EventSource reconnects on its own; the API resends the
 * current state on every (re)connection.
 */
export interface JobStream {
  addEventListener(type: 'job', listener: (event: MessageEvent<string>) => void): void
  onerror: ((event: Event) => void) | null
  close(): void
}

export function openJobStream(url: string): JobStream {
  return new EventSource(url) as unknown as JobStream
}
