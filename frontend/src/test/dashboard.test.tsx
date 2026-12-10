import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi } from './api'
import { byCategory, loggedInRoutes, summary } from './fixtures'
import { renderApp, USER } from './render'

const stat = (label: string) => within(screen.getByText(label).closest('div')!)

describe('dashboard', () => {
  it('mostra os indicadores do mês atual', async () => {
    const api = mockApi(loggedInRoutes())
    renderApp('/')

    await screen.findByText('Saldo atual')
    expect(stat('Saldo atual').getByText(/4\.579,65/)).toBeInTheDocument()
    expect(stat('Saldo atual').getByText(/Previsto: R\$\s4\.499,65/)).toBeInTheDocument()
    expect(stat('Receitas do mês').getByText(/3\.500,00/)).toBeInTheDocument()
    expect(stat('Receitas do mês').getByText(/Mês anterior: R\$\s3\.000,00/)).toBeInTheDocument()
    expect(stat('Despesas do mês').getByText(/420,35/)).toBeInTheDocument()
    expect(stat('Resultado do mês').getByText(/A pagar: R\$\s80,00/)).toBeInTheDocument()

    expect(api.find('GET', '/dashboard/summary/')[0].params).toEqual({ month: '2026-03' })
    expect(api.find('GET', '/dashboard/monthly/')[0].params).toEqual({
      until: '2026-03',
      months: 6,
    })
  })

  it('mostra as despesas por categoria com valor e percentual', async () => {
    mockApi(loggedInRoutes())
    renderApp('/')

    const section = within(
      (await screen.findByRole('heading', { name: 'Despesas por categoria' })).closest('section')!,
    )
    expect(section.getByText('Mercado')).toBeInTheDocument()
    expect(section.getByText(/320,35 · 76,2%/)).toBeInTheDocument()
    expect(section.getByText('Sem categoria')).toBeInTheDocument()
  })

  it('oferece a evolução mensal também em tabela', async () => {
    mockApi(loggedInRoutes())
    const { user } = renderApp('/')

    await user.click(await screen.findByText('Ver como tabela'))
    const march = within(screen.getByRole('cell', { name: 'mar/26' }).closest('tr')!)
    expect(march.getAllByRole('cell').map((c) => c.textContent)).toEqual([
      'mar/26',
      'R$ 3.500,00',
      'R$ 420,35',
      'R$ 3.079,65',
    ])
    expect(screen.getByRole('cell', { name: 'out/25' })).toBeInTheDocument()
  })

  it('lista as movimentações recentes do mês', async () => {
    const api = mockApi(loggedInRoutes())
    renderApp('/')

    expect(await screen.findByRole('cell', { name: 'Compras do mês' })).toBeInTheDocument()
    expect(api.find('GET', '/transactions/')[0].params).toEqual({
      date_from: '2026-03-01',
      date_to: '2026-03-31',
      page_size: 5,
    })
  })

  it('recarrega os indicadores ao trocar de mês', async () => {
    const api = mockApi(loggedInRoutes())
    renderApp('/')

    fireEvent.change(await screen.findByLabelText('Mês de referência'), {
      target: { value: '2026-02' },
    })
    await vi.waitFor(() =>
      expect(api.find('GET', '/dashboard/summary/').at(-1)!.params).toEqual({
        month: '2026-02',
      }),
    )
    expect(api.find('GET', '/transactions/').at(-1)!.params).toMatchObject({
      date_from: '2026-02-01',
      date_to: '2026-02-28',
    })
  })

  it('trata mês sem despesas e usuário sem nome', async () => {
    mockApi({
      ...loggedInRoutes(),
      'GET /auth/me/': { data: { ...USER, first_name: '' } },
      'GET /dashboard/by-category/': { data: { ...byCategory, total: '0.00', categories: [] } },
      'GET /transactions/': { data: { count: 0, next: null, previous: null, results: [] } },
    })
    renderApp('/')

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
    expect(await screen.findByText('Sem despesas realizadas neste mês.')).toBeInTheDocument()
    expect(screen.getByText('Nenhuma movimentação neste mês.')).toBeInTheDocument()
  })

  it('mostra o estado de carregamento e permite tentar de novo após erro', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'GET /dashboard/summary/': { status: 500 } })
    const { user } = renderApp('/')

    expect(await screen.findByRole('status')).toHaveTextContent('Carregando')
    await user.click(await screen.findByRole('button', { name: 'Tentar novamente' }))

    api.set('GET /dashboard/summary/', { data: summary })
    await user.click(screen.getByRole('button', { name: 'Tentar novamente' }))
    expect(await screen.findByText('Saldo atual')).toBeInTheDocument()
  })
})

describe('orçamentos no dashboard', () => {
  it('lista os orçamentos do mês, os mais consumidos primeiro', async () => {
    const api = mockApi(loggedInRoutes())
    renderApp('/')

    const section = within(
      (await screen.findByRole('heading', { name: 'Orçamentos do mês' })).closest('section')!,
    )
    const meters = section.getAllByRole('meter')
    expect(meters.map((m) => m.getAttribute('aria-label'))).toEqual([
      'Consumo de Mercado',
      'Consumo de Geral',
    ])
    expect(section.getByText('Limite ultrapassado')).toBeInTheDocument()
    expect(api.find('GET', '/budgets/')[0].params).toEqual({ month: '2026-03' })
  })

  it('sugere definir limites quando não há orçamentos', async () => {
    mockApi({ ...loggedInRoutes(), 'GET /budgets/': { data: [] } })
    renderApp('/')
    expect(await screen.findByRole('link', { name: 'Definir limites' })).toHaveAttribute(
      'href',
      '/orcamentos',
    )
  })
})

describe('estornos e metas no dashboard', () => {
  it('mostra estornos descontados e o saldo livre de metas', async () => {
    mockApi({
      ...loggedInRoutes(),
      'GET /dashboard/summary/': {
        data: {
          ...summary,
          refunds: '50.00',
          reserved_for_goals: '1250.00',
          available_balance: '3329.65',
        },
      },
    })
    renderApp('/')
    await screen.findByText('Saldo atual')
    expect(stat('Saldo atual').getByText(/Livre de metas: R\$\s3\.329,65/)).toBeInTheDocument()
    expect(
      stat('Despesas do mês').getByText(/Já descontados estornos de R\$\s50,00/),
    ).toBeInTheDocument()
  })
})
