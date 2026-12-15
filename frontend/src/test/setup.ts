import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

// jsdom não implementa <dialog> modal nem ResizeObserver (usado pelos gráficos).
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
  this.open = true
}
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
  this.open = false
  this.dispatchEvent(new Event('close'))
}
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
}

// O primeiro teste de cada arquivo carrega o app inteiro; com vários arquivos em
// paralelo isso pode passar de 1 s (o padrão). A espera termina assim que o
// elemento aparece, então o limite maior não deixa os testes mais lentos.
configure({ asyncUtilTimeout: 3000 })

beforeEach(() => {
  // Só o relógio é falso; timers reais mantêm React Query e user-event funcionando.
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-03-15T12:00:00-03:00'))
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})
