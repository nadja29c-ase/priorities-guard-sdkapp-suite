/**
 * MCP Apps handshake for the PG ChatGPT widget.
 *
 * WHY THIS EXISTS (2026-12-17 outage): the resource is served as
 * `text/html;profile=mcp-app`, and ChatGPT's sandbox now waits for the widget
 * to complete the MCP Apps lifecycle — send `ui/initialize`, then
 * `ui/notifications/initialized`. Without it the host logs
 * "[sandbox] MCP app initialization timed out" after 5s and removes the
 * iframe, even though the bundle ran without error. Verified in ChatGPT web
 * DevTools: PG_WIDGET_BUILD logged, then the sandbox timeout.
 *
 * SCOPE: handshake only. All data flow (toolOutput, set_globals, callTool,
 * widgetState, displayMode, iOS fixes, error reporter) stays on window.openai
 * and is not touched here.
 *
 * WHY NOT ext-apps' `App.connect()` / `useApp()` (what PG-Claude uses):
 * in @modelcontextprotocol/ext-apps 1.7.5, `connect()` sends
 * `ui/notifications/initialized` only after the host's initialize result
 * passes its zod schema. A response ChatGPT shapes slightly differently would
 * throw, close the transport, and never send `initialized` — the exact
 * deadlock this outage is about. It would also pull the MCP SDK + zod into
 * the bundle and install auto-resize logic that competes with the existing
 * notifyIntrinsicHeight / iOS sizing fixes.
 *
 * So: `initialized` is sent on ANY reply to our request (result or error,
 * no shape check), or after FALLBACK_MS if no reply arrives — whichever comes
 * first, exactly once.
 *
 * ext-apps is used for TYPES ONLY (`import type`, erased at build — zero
 * bundle bytes). It is pinned exactly (1.7.5, the version PG-Claude already
 * ships) so tsc checks our message shapes and protocol version against one
 * fixed spec revision. If a future bump changes LATEST_PROTOCOL_VERSION,
 * the annotated constant below stops compiling — deliberately.
 */
import type {
  LATEST_PROTOCOL_VERSION,
  McpUiInitializeRequest,
  McpUiInitializedNotification,
} from '@modelcontextprotocol/ext-apps'

const PROTOCOL_VERSION: typeof LATEST_PROTOCOL_VERSION = '2026-01-26'

/** String id: cannot collide with numeric ids a host-injected bridge may use. */
export const INITIALIZE_REQUEST_ID = 'pg-ui-initialize-1'

/**
 * If the host never replies, send `initialized` anyway well inside ChatGPT's
 * 5s budget. A notification the host doesn't need is harmless; a missing one
 * tears the widget down.
 */
export const FALLBACK_MS = 1500

type JsonRpcRequest<T extends { method: string; params?: unknown }> = T & { jsonrpc: '2.0'; id: string }
type JsonRpcNotification<T extends { method: string; params?: unknown }> = T & { jsonrpc: '2.0' }

export interface HandshakeOptions {
  /** Window to talk to. Defaults to window.parent. */
  target?: Window
  /** Window whose 'message' events we listen on. Defaults to window. */
  self?: Window
  fallbackMs?: number
  appVersion?: string
}

let started = false

/**
 * Start the handshake. Idempotent: only the first call in a page does
 * anything. No-op when not framed (standalone dev page / Playwright), so it
 * never posts to ourselves.
 */
export function startMcpAppsHandshake(options: HandshakeOptions = {}): void {
  if (started) return
  const self = options.self ?? window
  const target = options.target ?? self.parent
  if (!target || target === self) return
  started = true

  let initializedSent = false
  let timer: ReturnType<typeof setTimeout> | undefined

  const sendInitialized = (): void => {
    if (initializedSent) return
    initializedSent = true
    if (timer !== undefined) clearTimeout(timer)
    self.removeEventListener('message', onMessage)
    const note: JsonRpcNotification<McpUiInitializedNotification> = {
      jsonrpc: '2.0',
      method: 'ui/notifications/initialized',
      params: {},
    }
    try {
      target.postMessage(note, '*')
    } catch (e) {
      console.warn('PG widget: initialized postMessage failed', e)
    }
  }

  function onMessage(event: MessageEvent): void {
    if (event.source !== target) return
    const data: unknown = event.data
    if (!data || typeof data !== 'object') return
    const msg = data as { jsonrpc?: unknown; id?: unknown }
    // Any reply to OUR request completes the handshake — result OR error,
    // no inspection of the result's shape (see header: deadlock avoidance).
    if (msg.jsonrpc === '2.0' && msg.id === INITIALIZE_REQUEST_ID && ('result' in msg || 'error' in msg)) {
      sendInitialized()
    }
  }

  self.addEventListener('message', onMessage)

  const request: JsonRpcRequest<McpUiInitializeRequest> = {
    jsonrpc: '2.0',
    id: INITIALIZE_REQUEST_ID,
    method: 'ui/initialize',
    params: {
      appInfo: { name: 'priority-guardian-widget', version: options.appVersion ?? '1.0.0' },
      appCapabilities: {},
      protocolVersion: PROTOCOL_VERSION,
    },
  }

  timer = setTimeout(sendInitialized, options.fallbackMs ?? FALLBACK_MS)

  try {
    target.postMessage(request, '*')
  } catch (e) {
    // Posting failed: don't wait for a reply that can't come.
    console.warn('PG widget: ui/initialize postMessage failed', e)
    sendInitialized()
  }
}

/** Test-only: reset module state between tests. */
export function __resetHandshakeForTesting(): void {
  started = false
}
