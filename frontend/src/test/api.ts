import { AxiosError, type AxiosAdapter, type InternalAxiosRequestConfig } from 'axios'
import { api } from '../api/client'

/** Uma requisição recebida pela API falsa. */
export interface Call {
  method: string
  url: string
  params: Record<string, unknown>
  data: unknown
}

type Reply = { status?: number; data?: unknown }
type Handler = Reply | ((call: Call) => Reply)

/**
 * Substitui a camada HTTP do cliente por rotas em memória.
 *
 * As rotas são `"MÉTODO /url/"`. Requisições sem rota falham o teste, para
 * nenhum acesso passar despercebido.
 */
export function mockApi(routes: Record<string, Handler>) {
  const calls: Call[] = []

  const adapter: AxiosAdapter = async (config: InternalAxiosRequestConfig) => {
    const method = (config.method ?? 'get').toUpperCase()
    const url = config.url ?? ''
    const call: Call = {
      method,
      url,
      params: config.params ?? {},
      data: typeof config.data === 'string' ? JSON.parse(config.data) : config.data,
    }
    calls.push(call)

    const handler = routes[`${method} ${url}`]
    if (!handler) throw new Error(`Requisição sem mock: ${method} ${url}`)
    const reply = typeof handler === 'function' ? handler(call) : handler
    const response = {
      data: reply.data ?? null,
      status: reply.status ?? 200,
      statusText: '',
      headers: {},
      config,
    }
    if (response.status >= 400) {
      throw new AxiosError('Erro', 'ERR_BAD_REQUEST', config, null, response)
    }
    return response
  }

  api.defaults.adapter = adapter

  return {
    calls,
    /** Chamadas feitas com o método e a url informados. */
    find: (method: string, url: string) =>
      calls.filter((c) => c.method === method && c.url === url),
    set: (route: string, handler: Handler) => {
      routes[route] = handler
    },
  }
}

export const page = <T>(results: T[]) => ({
  count: results.length,
  next: null,
  previous: null,
  results,
})
