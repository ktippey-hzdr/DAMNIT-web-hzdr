import '@testing-library/jest-dom/vitest'
import { configure } from '@testing-library/react'

// findBy*/waitFor give up after 1 s by default; a busy CI runner has needed
// 1.7 s for a re-render. Wait longer instead of failing at random.
configure({ asyncUtilTimeout: 5000 })

// Node 25+ has its own global localStorage/sessionStorage, which shadows
// jsdom's: without --localstorage-file it is undefined (Node 26) or throws
// (Node 24 with --experimental-webstorage). Always use jsdom's storage, so the
// suite behaves the same on every Node version.
const jsdomWindow = (globalThis as { jsdom?: { window: Window } }).jsdom?.window
if (jsdomWindow) {
  for (const name of ['localStorage', 'sessionStorage'] as const) {
    Object.defineProperty(globalThis, name, {
      configurable: true,
      writable: true,
      value: jsdomWindow[name],
    })
  }
}

// Stub browser APIs that plotly.js / mapbox-gl require in jsdom
window.URL.createObjectURL = () => ''
window.URL.revokeObjectURL = () => undefined
HTMLCanvasElement.prototype.getContext = (() =>
  null) as unknown as typeof HTMLCanvasElement.prototype.getContext

// Mantine requires matchMedia (not in jsdom)
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
})
