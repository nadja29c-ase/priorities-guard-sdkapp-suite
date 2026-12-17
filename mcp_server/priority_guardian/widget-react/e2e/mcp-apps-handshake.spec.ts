import { test, expect, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

/**
 * Integration layer for the 2026-12-17 outage fix (MCP Apps handshake).
 *
 * Real Chromium, real cross-window postMessage, the built bundle on disk,
 * loaded inside an iframe under a local host page — i.e. the widget is
 * genuinely framed, so window.parent is the host and the handshake runs.
 *
 * Host A ("strict MCP Apps host") models what ChatGPT's sandbox was observed
 * doing in DevTools: wait for ui/notifications/initialized, and tear the
 * iframe down if it hasn't arrived within 5s.
 *
 * Host B ("window.openai-only host") never speaks MCP Apps: it ignores every
 * message and never tears down. The card must still render from
 * window.openai.toolOutput — the pre-existing data path, unchanged.
 *
 * window.openai is injected into the widget frame via addInitScript (runs in
 * every frame before page scripts), matching how ChatGPT provides it.
 *
 * NOT a substitute for a real ChatGPT web + iOS session — that remains the
 * required primary evidence. PG_HARNESS_BUNDLE=<path> runs this against any
 * other bundle (e.g. the pre-fix one, to confirm Host A reproduces the outage).
 */

const BUNDLE = resolve(process.env.PG_HARNESS_BUNDLE ?? '../widgets/pg-dashboard.html')
const TEARDOWN_MS = 5000
const PRIORITY_NAME = 'Harness Priority Card'

function hostPage(mode: 'strict' | 'openai-only'): string {
  return `<!doctype html><html><body>
<div id="frame-wrap"><iframe id="w" src="/__widget.html" style="width:700px;height:900px"></iframe></div>
<script>
  window.__log = [];
  window.__initialized = 0;
  window.__torndown = false;
  const mode = ${JSON.stringify(mode)};
  const frame = document.getElementById('w');
  window.addEventListener('message', (e) => {
    if (e.source !== frame.contentWindow) return;
    const m = e.data;
    if (!m || m.jsonrpc !== '2.0') return;
    window.__log.push(m.method ?? ('reply:' + m.id));
    if (mode !== 'strict') return;           // Host B ignores MCP Apps traffic entirely
    if (m.method === 'ui/initialize' && m.id !== undefined) {
      frame.contentWindow.postMessage({ jsonrpc: '2.0', id: m.id, result: {
        protocolVersion: m.params.protocolVersion,
        hostInfo: { name: 'pg-harness', version: '0' },
        hostCapabilities: {},
        hostContext: { displayMode: 'inline' },
      }}, '*');
    }
    if (m.method === 'ui/notifications/initialized') window.__initialized++;
  });
  if (mode === 'strict') {
    setTimeout(() => {
      if (!window.__initialized) { window.__torndown = true; document.getElementById('frame-wrap').remove(); }
    }, ${TEARDOWN_MS});
  }
</script></body></html>`
}

async function setup(page: Page, mode: 'strict' | 'openai-only') {
  await page.route('**/__host.html', (r) => r.fulfill({ contentType: 'text/html', body: hostPage(mode) }))
  await page.route('**/__widget.html', (r) => r.fulfill({ contentType: 'text/html', body: readFileSync(BUNDLE, 'utf8') }))
  await page.addInitScript((name) => {
    if (window === window.top) return // only the widget frame gets window.openai
    ;(window as unknown as { openai: Record<string, unknown> }).openai = {
      displayMode: 'inline',
      locale: 'en-US',
      toolOutput: {
        structuredContent: {
          data: {
            google_connected: false,
            available_keywords: [],
            priorities: [{
              id: 'p1', name, type: 'flexible', calendarKeyword: 'P1', status: 'active',
              weeklyHourTarget: 5, weeklyHourActual: 2, deliverables: [], goals: [],
            }],
          },
        },
      },
      callTool: async () => ({ structuredContent: { data: { priorities: [] } } }),
      notifyIntrinsicHeight: () => {},
      setWidgetState: () => {},
      widgetState: undefined,
    }
  }, PRIORITY_NAME)
  await page.goto('/__host.html')
}

test('strict MCP Apps host: handshake completes once, iframe survives the 5s teardown, card renders', async ({ page }) => {
  await setup(page, 'strict')
  const widget = page.frameLocator('#w')
  await expect(widget.getByText(PRIORITY_NAME)).toBeVisible()

  await page.waitForTimeout(TEARDOWN_MS + 750)
  expect(await page.evaluate(() => (window as unknown as { __torndown: boolean }).__torndown)).toBe(false)
  await expect(widget.getByText(PRIORITY_NAME)).toBeVisible()

  const log = await page.evaluate(() => (window as unknown as { __log: string[] }).__log)
  expect(log.filter((m) => m === 'ui/initialize')).toHaveLength(1)
  expect(log.filter((m) => m === 'ui/notifications/initialized')).toHaveLength(1)
  expect(log.indexOf('ui/initialize')).toBeLessThan(log.indexOf('ui/notifications/initialized'))
  expect(await widget.locator('body').getAttribute('data-pg-build')).toMatch(/^\d{4}-\d{2}-\d{2}T/)
})

test('window.openai-only host (no MCP Apps replies, no teardown): card still renders from toolOutput', async ({ page }) => {
  await setup(page, 'openai-only')
  const widget = page.frameLocator('#w')
  await expect(widget.getByText(PRIORITY_NAME)).toBeVisible()

  // Host never replies; the widget's fallback still sends initialized once,
  // which a non-MCP-Apps host simply ignores. Nothing else changes.
  await page.waitForTimeout(2500)
  const log = await page.evaluate(() => (window as unknown as { __log: string[] }).__log)
  expect(log.filter((m) => m === 'ui/notifications/initialized')).toHaveLength(1)
  await expect(widget.getByText(PRIORITY_NAME)).toBeVisible()
})
