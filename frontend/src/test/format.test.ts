import { describe, expect, it } from 'vitest'
import { parseApiError } from '../api/client'
import { AxiosError } from 'axios'
import { monthLabel, monthRange } from '../lib/format'

describe('formatação', () => {
  it('calcula o último dia do mês, inclusive em ano bissexto', () => {
    expect(monthRange('2028-02')).toEqual({ date_from: '2028-02-01', date_to: '2028-02-29' })
    expect(monthRange('2026-12')).toEqual({ date_from: '2026-12-01', date_to: '2026-12-31' })
  })

  it('rotula meses de forma curta', () => {
    expect(monthLabel('2026-01')).toBe('jan/26')
  })
})

describe('erros da API', () => {
  const error = (status: number, data: unknown) =>
    new AxiosError('x', 'ERR', undefined, null, {
      status,
      data,
      statusText: '',
      headers: {},
      config: {} as never,
    })

  it('separa erros de campo de erros gerais', () => {
    expect(
      parseApiError(error(400, { name: ['Já existe.'], non_field_errors: ['Geral.'] })),
    ).toEqual({ fields: { name: 'Já existe.' }, message: 'Geral.' })
  })

  it('usa uma mensagem genérica para falhas sem detalhes', () => {
    expect(parseApiError(new Error('rede')).message).toMatch(/Não foi possível/)
    expect(parseApiError(error(500, '<html>')).message).toMatch(/Não foi possível/)
  })
})
