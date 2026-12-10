import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi, page } from './api'
import { loggedInRoutes, recurrences, transactions } from './fixtures'
import { renderApp } from './render'

const row = () => within(screen.getByText('Feira semanal').closest('tr')!)

describe('recorrências', () => {
  it('lança as ocorrências vencidas antes de carregar os saldos', async () => {
    const api = mockApi({
      ...loggedInRoutes(),
      'POST /recurrences/generate/': { data: { created: 2, failed: [] } },
    })
    renderApp('/')

    await screen.findByText('Saldo atual')
    const order = api.calls.map((c) => `${c.method} ${c.url}`)
    expect(order.filter((c) => c === 'POST /recurrences/generate/')).toHaveLength(1)
    expect(order.indexOf('POST /recurrences/generate/')).toBeLessThan(
      order.indexOf('GET /dashboard/summary/'),
    )
  })

  it('não bloqueia o app se a geração falhar', async () => {
    mockApi({ ...loggedInRoutes(), 'POST /recurrences/generate/': { status: 500 } })
    renderApp('/')
    expect(await screen.findByText('Saldo atual')).toBeInTheDocument()
  })

  it('lista regra, frequência, próxima data e situação', async () => {
    mockApi(loggedInRoutes())
    renderApp('/recorrencias')

    await screen.findByText('Feira semanal')
    expect(row().getByText('Despesa · Corrente · Mercado')).toBeInTheDocument()
    expect(row().getByText('Semanal')).toBeInTheDocument()
    expect(row().getByText('20/04/2026')).toBeInTheDocument()
    expect(row().getByText('Ativa')).toBeInTheDocument()
    expect(row().getByText(/120,00/)).toBeInTheDocument()
  })

  it('cadastra uma recorrência mensal com data final', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'POST /recurrences/': { status: 201 } })
    const { user } = renderApp('/recorrencias')

    await user.click(await screen.findByRole('button', { name: 'Nova recorrência' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Nova recorrência' }))
    expect(dialog.getByText(/criados como pendentes/)).toBeInTheDocument()
    await user.type(dialog.getByLabelText('Descrição'), 'Aluguel')
    await user.type(dialog.getByLabelText(/Valor/), '1500')
    await user.selectOptions(dialog.getByLabelText('Conta'), 'Corrente')
    await user.selectOptions(dialog.getByLabelText('Categoria'), 'Mercado')
    await user.type(dialog.getByLabelText(/Data final/), '2026-12-31')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(api.find('POST', '/recurrences/')[0].data).toEqual({
      type: 'expense',
      description: 'Aluguel',
      amount: '1500',
      account: 1,
      destination_account: null,
      category: 20,
      frequency: 'monthly',
      start_date: '2026-03-15',
      end_date: '2026-12-31',
    })
  })

  it('não aceita data final anterior à inicial', async () => {
    const api = mockApi(loggedInRoutes())
    const { user } = renderApp('/recorrencias')

    await user.click(await screen.findByRole('button', { name: 'Nova recorrência' }))
    const dialog = within(screen.getByRole('dialog'))
    await user.type(dialog.getByLabelText('Descrição'), 'Academia')
    await user.type(dialog.getByLabelText(/Valor/), '99.9')
    await user.selectOptions(dialog.getByLabelText('Conta'), 'Corrente')
    await user.type(dialog.getByLabelText(/Data final/), '2026-01-01')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    expect(
      dialog.getByText('A data final deve ser igual ou posterior à inicial.'),
    ).toBeInTheDocument()
    expect(api.find('POST', '/recurrences/')).toHaveLength(0)
  })

  it('edita sem alterar frequência nem data inicial', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'PATCH /recurrences/5/': { data: {} } })
    const { user } = renderApp('/recorrencias')

    await screen.findByText('Feira semanal')
    await user.click(row().getByRole('button', { name: 'Editar' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Editar recorrência' }))
    expect(dialog.queryByLabelText('Frequência')).toBeNull()
    expect(dialog.getByText(/Semanal, desde 02\/03\/2026/)).toBeInTheDocument()
    await user.clear(dialog.getByLabelText(/Valor/))
    await user.type(dialog.getByLabelText(/Valor/), '130')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(api.find('PATCH', '/recurrences/5/')).toHaveLength(1))
    const data = api.find('PATCH', '/recurrences/5/')[0].data as Record<string, unknown>
    expect(data).toMatchObject({ amount: '130', end_date: null })
    expect(data).not.toHaveProperty('frequency')
    expect(data).not.toHaveProperty('start_date')
  })

  it('pausa e retoma', async () => {
    const api = mockApi({
      ...loggedInRoutes(),
      'GET /recurrences/': { data: [recurrences[0], { ...recurrences[0], id: 6, description: 'Clube', status: 'paused' }] },
      'POST /recurrences/5/pause/': { data: {} },
      'POST /recurrences/6/resume/': { data: {} },
    })
    const { user } = renderApp('/recorrencias')

    await screen.findByText('Feira semanal')
    const paused = within(screen.getByText('Clube').closest('tr')!)
    expect(paused.getByText('Pausada')).toBeInTheDocument()
    expect(paused.getByText('—')).toBeInTheDocument()
    await user.click(row().getByRole('button', { name: 'Pausar' }))
    await user.click(paused.getByRole('button', { name: 'Retomar' }))
    await vi.waitFor(() => {
      expect(api.find('POST', '/recurrences/5/pause/')).toHaveLength(1)
      expect(api.find('POST', '/recurrences/6/resume/')).toHaveLength(1)
    })
  })

  it('mostra o histórico de ocorrências da regra', async () => {
    const api = mockApi({
      ...loggedInRoutes(),
      'GET /transactions/': { data: page([{ ...transactions[0], recurrence: 5 }]) },
    })
    const { user } = renderApp('/recorrencias')

    await screen.findByText('Feira semanal')
    await user.click(row().getByRole('button', { name: 'Ocorrências (7)' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Ocorrências: Feira semanal' }))
    expect(await dialog.findByRole('cell', { name: 'Compras do mês' })).toBeInTheDocument()
    expect(api.find('GET', '/transactions/').at(-1)!.params).toMatchObject({ recurrence: 5 })
  })
})
