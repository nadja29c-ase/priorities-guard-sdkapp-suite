/**
 * MCP Apps handshake (2026-12-17 outage fix).
 *
 * A real jsdom iframe's contentWindow stands in for the host (window.parent),
 * so MessageEvent.source is a genuine WindowProxy and the source check is
 * exercised for real, not stubbed.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import {
  startMcpAppsHandshake,
  __resetHandshakeForTesting,
  INITIALIZE_REQUEST_ID,
  FALLBACK_MS,
} from '../mcpAppsHandshake'

const INIT = 'ui/initialize'
const INITIALIZED = 'ui/notifications/initialized'

let host: Window
let iframe: HTMLIFrameElement
let posted: ReturnType<typeof vi.fn>

function methodsPosted(): string[] {
  return posted.mock.calls.map((c) => (c[0] as { method: string }).method)
}
function countInitialized(): number {
  return methodsPosted().filter((m) => m === INITIALIZED).length
}
function hostReplies(data: unknown, source: Window | null = host): void {
  window.dispatchEvent(new MessageEvent('message', { data, source }))
}

beforeEach(() => {
  vi.useFakeTimers()
  __resetHandshakeForTesting()
  iframe = document.createElement('iframe')
  document.body.appendChild(iframe)
  host = iframe.contentWindow as Window
  posted = vi.fn()
  host.postMessage = posted as unknown as Window['postMessage']
})

afterEach(() => {
  vi.runOnlyPendingTimers()
  vi.useRealTimers()
  iframe.remove()
})

describe('startMcpAppsHandshake', () => {
  it('posts ui/initialize to the host immediately, with a spec-shaped request', () => {
    startMcpAppsHandshake({ target: host, appVersion: 'build-x' })
    expect(posted).toHaveBeenCalledTimes(1)
    const [msg, origin] = posted.mock.calls[0]
    expect(origin).toBe('*')
    expect(msg).toEqual({
      jsonrpc: '2.0',
      id: INITIALIZE_REQUEST_ID,
      method: INIT,
      params: {
        appInfo: { name: 'priority-guardian-widget', version: 'build-x' },
        appCapabilities: {},
        protocolVersion: '2026-01-26',
      },
    })
  })

  it('sends initialized exactly once after a result reply — later replies and the fallback timer do not resend', () => {
    startMcpAppsHandshake({ target: host })
    hostReplies({ jsonrpc: '2.0', id: INITIALIZE_REQUEST_ID, result: { hostInfo: { name: 'chatgpt' } } })
    expect(countInitialized()).toBe(1)
    expect(posted.mock.calls[1][0]).toEqual({ jsonrpc: '2.0', method: INITIALIZED, params: {} })

    hostReplies({ jsonrpc: '2.0', id: INITIALIZE_REQUEST_ID, result: {} })
    vi.advanceTimersByTime(FALLBACK_MS * 3)
    expect(countInitialized()).toBe(1)
  })

  it.each([
    ['an error reply', { jsonrpc: '2.0', id: INITIALIZE_REQUEST_ID, error: { code: -32601, message: 'nope' } }],
    ['a null result', { jsonrpc: '2.0', id: INITIALIZE_REQUEST_ID, result: null }],
    ['a non-object result', { jsonrpc: '2.0', id: INITIALIZE_REQUEST_ID, result: 'ok' }],
    ['a result missing every spec field', { jsonrpc: '2.0', id: INITIALIZE_REQUEST_ID, result: { unexpected: true } }],
  ])('does not gate initialized on the reply shape: %s still completes the handshake', (_label, reply) => {
    startMcpAppsHandshake({ target: host })
    hostReplies(reply)
    expect(countInitialized()).toBe(1)
  })

  it('ignores replies from other windows, other ids, and non-JSON-RPC messages', () => {
    startMcpAppsHandshake({ target: host })
    hostReplies({ jsonrpc: '2.0', id: INITIALIZE_REQUEST_ID, result: {} }, window) // wrong source
    hostReplies({ jsonrpc: '2.0', id: 1, result: {} }) // someone else's request
    hostReplies({ jsonrpc: '2.0', method: 'ui/notifications/tool-result', params: {} }) // notification
    hostReplies('openai:set_globals') // non-object
    hostReplies(null)
    expect(countInitialized()).toBe(0)
  })

  it('falls back to sending initialized once if the host never replies, inside the 5s host budget', () => {
    expect(FALLBACK_MS).toBeLessThan(5000)
    startMcpAppsHandshake({ target: host })
    vi.advanceTimersByTime(FALLBACK_MS - 1)
    expect(countInitialized()).toBe(0)
    vi.advanceTimersByTime(1)
    expect(countInitialized()).toBe(1)
    // A late reply after the fallback must not produce a second notification.
    hostReplies({ jsonrpc: '2.0', id: INITIALIZE_REQUEST_ID, result: {} })
    expect(countInitialized()).toBe(1)
  })

  it('sends initialized immediately if posting ui/initialize throws', () => {
    const calls: string[] = []
    host.postMessage = ((msg: { method: string }) => {
      calls.push(msg.method)
      if (msg.method === INIT) throw new Error('boom')
    }) as unknown as Window['postMessage']
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    startMcpAppsHandshake({ target: host })
    expect(calls).toEqual([INIT, INITIALIZED])
  })

  it('is idempotent: a second start in the same page posts nothing', () => {
    startMcpAppsHandshake({ target: host })
    startMcpAppsHandshake({ target: host })
    expect(methodsPosted().filter((m) => m === INIT)).toHaveLength(1)
  })

  it('is a no-op when not framed (target is self) — standalone page / Playwright', () => {
    const spy = vi.spyOn(window, 'postMessage')
    startMcpAppsHandshake({ target: window, self: window })
    vi.advanceTimersByTime(FALLBACK_MS * 2)
    expect(spy).not.toHaveBeenCalled()
    spy.mockRestore()
  })

  it('does not read, replace, or call anything on window.openai', () => {
    const openai = (window as unknown as { openai: Record<string, unknown> }).openai
    const before = { ...openai }
    startMcpAppsHandshake({ target: host })
    hostReplies({ jsonrpc: '2.0', id: INITIALIZE_REQUEST_ID, result: {} })
    expect((window as unknown as { openai: unknown }).openai).toBe(openai)
    expect({ ...openai }).toEqual(before)
    for (const v of Object.values(openai)) {
      if (vi.isMockFunction(v)) expect(v).not.toHaveBeenCalled()
    }
  })
})

describe('main.tsx wiring', () => {
  it('starts the handshake once on load, before/independent of React render', async () => {
    vi.resetModules()
    const start = vi.fn()
    vi.doMock('../mcpAppsHandshake', () => ({ startMcpAppsHandshake: start }))
    await import('../main')
    expect(start).toHaveBeenCalledTimes(1)
    expect(start).toHaveBeenCalledWith({ appVersion: expect.any(String) })
    vi.doUnmock('../mcpAppsHandshake')
  })
})
