import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi, page } from './api'
import { goals, loggedInRoutes } from './fixtures'
import { renderApp } from './render'

const card = () => within(screen.getByRole('heading', { name: 'Viagem' }).closest('li')!)

const history = page([
  { id: 1, amount: '1500.00', date: '2026-01-05', note: 'Bônus', transaction: null, transaction_description: null },
  { id: 2, amount: '-250.00', date: '2026-02-10', note: '', transaction: null, transaction_description: null },
])

describe('metas', () => {
  it('mostra progresso, prazo e aporte mensal necessário', async () => {
    mockApi(loggedInRoutes())
    renderApp('/metas')

    await screen.findByRole('heading', { name: 'Viagem' })
    expect(card().getByText('Em andamento')).toBeInTheDocument()
    expect(card().getByText(/1\.250,00 de R\$\s5\.000,00 · 25%/)).toBeInTheDocument()
    expect(card().getByText(/Faltam R\$\s3\.750,00/)).toBeInTheDocument()
    expect(card().getByText('Data prevista: 31/12/2026')).toBeInTheDocument()
    expect(card().getByText(/Guarde R\$\s375,00 por mês/)).toBeInTheDocument()
    expect(card().getByRole('meter', { name: 'Progresso de Viagem' })).toHaveAttribute(
      'aria-valuenow',
      '25',
    )
  })

  it('destaca metas com prazo vencido', async () => {
    mockApi({
      ...loggedInRoutes(),
      'GET /goals/': {
        data: [{ ...goals[0], target_date: '2026-01-31', is_overdue: true, monthly_needed: null }],
      },
    })
    renderApp('/metas')
    expect(await screen.findByText('Prazo vencido em 31/01/2026')).toBeInTheDocument()
  })

  it('cria uma meta ligada à conta onde o dinheiro fica', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'POST /goals/': { status: 201 } })
    const { user } = renderApp('/metas')

    await user.click(await screen.findByRole('button', { name: 'Nova meta' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Nova meta' }))
    await user.type(dialog.getByLabelText('Nome'), 'Reserva de emergência')
    await user.type(dialog.getByLabelText(/Valor desejado/), '12000')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))
    expect(
      dialog.getByText('Selecione a conta onde o dinheiro fica guardado.'),
    ).toBeInTheDocument()

    const account = dialog.getByLabelText('Conta onde o dinheiro fica guardado')
    // Mostra o saldo livre de cada conta ativa.
    expect(within(account).getByRole('option', { name: /Corrente \(livre: R\$\s4\.079,65\)/ }))
      .toBeInTheDocument()
    expect(within(account).queryByRole('option', { name: /Antiga/ })).toBeNull()
    await user.selectOptions(account, '1')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(api.find('POST', '/goals/')[0].data).toEqual({
      name: 'Reserva de emergência',
      account: 1,
      target_amount: '12000',
      target_date: null,
    })
  })

  it('avisa quando o dinheiro reservado foi gasto', async () => {
    mockApi({
      ...loggedInRoutes(),
      'GET /goals/': { data: [{ ...goals[0], account_shortfall: '750.00' }] },
    })
    renderApp('/metas')
    expect(await screen.findByRole('alert')).toHaveTextContent(
      /Reserva descoberta: o saldo de Reserva está R\$\s750,00 abaixo do reservado/,
    )
    expect(screen.getByText('Guardado em Reserva')).toBeInTheDocument()
  })

  it('recusa aporte maior que o saldo livre da conta', async () => {
    mockApi({
      ...loggedInRoutes(),
      'GET /goals/7/contributions/': { data: history },
      'POST /goals/7/contributions/': {
        status: 400,
        data: { amount: ['Saldo livre insuficiente em Reserva: R$ 0,00.'] },
      },
    })
    const { user } = renderApp('/metas')

    await screen.findByRole('heading', { name: 'Viagem' })
    await user.click(card().getByRole('button', { name: 'Aportes' }))
    const dialog = within(screen.getByRole('dialog'))
    await user.type(dialog.getByLabelText(/Valor/), '100')
    await user.click(dialog.getByRole('button', { name: 'Registrar' }))
    expect(
      await dialog.findByText('Saldo livre insuficiente em Reserva: R$ 0,00.'),
    ).toBeInTheDocument()
  })

  it('registra aportes e resgates e mostra o histórico', async () => {
    const api = mockApi({
      ...loggedInRoutes(),
      'GET /goals/7/contributions/': { data: history },
      'POST /goals/7/contributions/': { status: 201 },
    })
    const { user } = renderApp('/metas')

    await screen.findByRole('heading', { name: 'Viagem' })
    await user.click(card().getByRole('button', { name: 'Aportes' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Aportes: Viagem' }))
    expect(dialog.getByText(/reservam parte do saldo de Reserva/)).toBeInTheDocument()

    const list = within(await dialog.findByRole('list', { name: 'Histórico de aportes' }))
    expect(list.getByText('Aporte · Bônus')).toBeInTheDocument()
    expect(list.getByText('Resgate')).toBeInTheDocument()

    await user.type(dialog.getByLabelText(/Valor/), '200')
    await user.click(dialog.getByRole('button', { name: 'Registrar' }))
    await user.selectOptions(dialog.getByLabelText('Operação'), 'Resgate')
    await user.type(dialog.getByLabelText(/Valor/), '50.5')
    await user.click(dialog.getByRole('button', { name: 'Registrar' }))

    await vi.waitFor(() => expect(api.find('POST', '/goals/7/contributions/')).toHaveLength(2))
    const [deposit, withdrawal] = api.find('POST', '/goals/7/contributions/')
    expect(deposit.data).toEqual({ amount: '200', date: '2026-03-15', note: '' })
    expect(withdrawal.data).toMatchObject({ amount: '-50.5' })
  })

  it('mostra a recusa de um resgate maior que o acumulado', async () => {
    mockApi({
      ...loggedInRoutes(),
      'GET /goals/7/contributions/': { data: history },
      'POST /goals/7/contributions/': {
        status: 400,
        data: { amount: ['O resgate excede o valor acumulado.'] },
      },
    })
    const { user } = renderApp('/metas')

    await screen.findByRole('heading', { name: 'Viagem' })
    await user.click(card().getByRole('button', { name: 'Aportes' }))
    const dialog = within(screen.getByRole('dialog'))
    await user.selectOptions(dialog.getByLabelText('Operação'), 'Resgate')
    await user.type(dialog.getByLabelText(/Valor/), '9999')
    await user.click(dialog.getByRole('button', { name: 'Registrar' }))
    expect(await dialog.findByText('O resgate excede o valor acumulado.')).toBeInTheDocument()
  })

  it('cancela uma meta', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'PATCH /goals/7/': { data: {} } })
    const { user } = renderApp('/metas')

    await screen.findByRole('heading', { name: 'Viagem' })
    await user.click(card().getByRole('button', { name: 'Cancelar' }))
    await vi.waitFor(() =>
      expect(api.find('PATCH', '/goals/7/')[0]?.data).toEqual({ status: 'cancelled' }),
    )
  })
})
