import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi } from './api'
import { loggedInRoutes, transactions } from './fixtures'
import { renderApp } from './render'

const row = (description: string) =>
  within(screen.getByRole('cell', { name: description }).closest('tr')!)

const lastList = (api: ReturnType<typeof mockApi>) =>
  api.find('GET', '/transactions/').at(-1)!.params

const options = (select: HTMLElement) =>
  within(select)
    .getAllByRole('option')
    .map((o) => o.textContent)

describe('listagem de movimentações', () => {
  it('mostra o mês atual com sinais, contas e situação', async () => {
    const api = mockApi(loggedInRoutes())
    renderApp('/movimentacoes')

    await screen.findByRole('cell', { name: 'Compras do mês' })
    expect(lastList(api)).toEqual({
      date_from: '2026-03-01',
      date_to: '2026-03-31',
      page: 1,
      page_size: 20,
    })
    expect(row('Compras do mês').getByText(/−R\$\s420,35/)).toBeInTheDocument()
    expect(row('Guardar').getByText('Corrente → Reserva')).toBeInTheDocument()
    expect(row('Guardar').getByText('Pendente')).toBeInTheDocument()
    // Só movimentações pendentes podem ser marcadas como realizadas.
    expect(row('Compras do mês').queryByRole('button', { name: 'Realizar' })).toBeNull()
  })

  it('aplica filtros e volta para a primeira página', async () => {
    const api = mockApi({
      ...loggedInRoutes(),
      'GET /transactions/': {
        data: { count: 45, next: 'x', previous: null, results: transactions },
      },
    })
    const { user } = renderApp('/movimentacoes')

    expect(await screen.findByText(/Página 1 de 3 · 45 registros/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Próxima' }))
    await vi.waitFor(() => expect(lastList(api).page).toBe(2))

    await user.selectOptions(screen.getByLabelText('Tipo'), 'Despesa')
    await user.type(screen.getByPlaceholderText('Buscar descrição'), 'pão')
    await vi.waitFor(() =>
      expect(lastList(api)).toMatchObject({ type: 'expense', search: 'pão', page: 1 }),
    )
  })

  it('informa quando não há resultados', async () => {
    mockApi({
      ...loggedInRoutes(),
      'GET /transactions/': { data: { count: 0, next: null, previous: null, results: [] } },
    })
    renderApp('/movimentacoes')
    expect(await screen.findByText('Nenhuma movimentação encontrada.')).toBeInTheDocument()
  })

  it('marca uma movimentação pendente como realizada', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'PATCH /transactions/101/': { data: {} } })
    const { user } = renderApp('/movimentacoes')

    await screen.findByRole('cell', { name: 'Guardar' })
    await user.click(row('Guardar').getByRole('button', { name: 'Realizar' }))
    await vi.waitFor(() =>
      expect(api.find('PATCH', '/transactions/101/')[0]?.data).toEqual({ status: 'paid' }),
    )
  })
})

describe('registro de movimentações', () => {
  async function openForm() {
    const api = mockApi({ ...loggedInRoutes(), 'POST /transactions/': { status: 201 } })
    const view = renderApp('/movimentacoes')
    await view.user.click(await screen.findByRole('button', { name: 'Nova movimentação' }))
    const dialog = within(screen.getByRole('dialog'))
    await dialog.findByLabelText('Conta')
    return { api, dialog, ...view }
  }

  it('registra uma despesa com conta e categoria', async () => {
    const { api, dialog, user } = await openForm()

    await user.type(dialog.getByLabelText('Descrição'), 'Padaria')
    await user.type(dialog.getByLabelText(/valor/i), '59.90')
    await user.selectOptions(dialog.getByLabelText('Conta'), 'Corrente')
    await user.selectOptions(dialog.getByLabelText('Categoria'), 'Mercado')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(api.find('POST', '/transactions/')).toHaveLength(1))
    expect(api.find('POST', '/transactions/')[0].data).toEqual({
      type: 'expense',
      description: 'Padaria',
      amount: '59.90',
      // Meio-dia no fuso local, para a data não mudar ao converter para UTC.
      transaction_date: '2026-03-15T15:00:00.000Z',
      account: 1,
      destination_account: null,
      category: 20,
      status: 'paid',
    })
  })

  it('oferece apenas contas ativas e categorias do tipo escolhido', async () => {
    const { dialog, user } = await openForm()

    expect(options(dialog.getByLabelText('Conta'))).toEqual([
      'Selecione…',
      'Corrente',
      'Reserva',
    ])
    expect(options(dialog.getByLabelText('Categoria'))).toEqual(['Sem categoria', 'Mercado'])

    await user.selectOptions(dialog.getByLabelText('Tipo'), 'Receita')
    expect(options(dialog.getByLabelText('Categoria'))).toEqual(['Sem categoria', 'Salário'])
  })

  it('exige conta de destino em transferências e não envia categoria', async () => {
    const { api, dialog, user } = await openForm()

    await user.selectOptions(dialog.getByLabelText('Categoria'), 'Mercado')
    await user.selectOptions(dialog.getByLabelText('Tipo'), 'Transferência')
    expect(dialog.queryByLabelText('Categoria')).not.toBeInTheDocument()

    await user.type(dialog.getByLabelText('Descrição'), 'Reserva mensal')
    await user.type(dialog.getByLabelText(/valor/i), '100')
    await user.selectOptions(dialog.getByLabelText('Conta de origem'), 'Corrente')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))
    expect(await dialog.findByText('Selecione a conta de destino.')).toBeInTheDocument()
    expect(api.find('POST', '/transactions/')).toHaveLength(0)

    await user.selectOptions(dialog.getByLabelText('Conta de destino'), 'Reserva')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))
    await vi.waitFor(() => expect(api.find('POST', '/transactions/')).toHaveLength(1))
    expect(api.find('POST', '/transactions/')[0].data).toMatchObject({
      type: 'transfer',
      account: 1,
      destination_account: 2,
      category: null,
    })
  })

  it('recusa valores zerados ou inválidos', async () => {
    const { api, dialog, user } = await openForm()

    await user.type(dialog.getByLabelText('Descrição'), 'Teste')
    await user.type(dialog.getByLabelText(/valor/i), '0')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    expect(await dialog.findByText('O valor deve ser maior que zero.')).toBeInTheDocument()
    expect(dialog.getByText('Selecione a conta.')).toBeInTheDocument()
    expect(api.find('POST', '/transactions/')).toHaveLength(0)
  })

  it('mostra os erros de validação do backend', async () => {
    const { api, dialog, user } = await openForm()
    api.set('POST /transactions/', {
      status: 400,
      data: { category: ['A categoria não corresponde ao tipo da movimentação.'] },
    })

    await user.type(dialog.getByLabelText('Descrição'), 'Teste')
    await user.type(dialog.getByLabelText(/valor/i), '10')
    await user.selectOptions(dialog.getByLabelText('Conta'), 'Corrente')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    expect(
      await dialog.findByText('A categoria não corresponde ao tipo da movimentação.'),
    ).toBeInTheDocument()
  })

  it('edita sem alterar a data e hora originais', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'PATCH /transactions/100/': { data: {} } })
    const { user } = renderApp('/movimentacoes')

    await screen.findByRole('cell', { name: 'Compras do mês' })
    await user.click(row('Compras do mês').getByRole('button', { name: 'Editar' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Editar movimentação' }))
    expect(dialog.getByLabelText('Data')).toHaveValue('2026-03-10')
    await user.clear(dialog.getByLabelText(/valor/i))
    await user.type(dialog.getByLabelText(/valor/i), '400')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(api.find('PATCH', '/transactions/100/')).toHaveLength(1))
    expect(api.find('PATCH', '/transactions/100/')[0].data).toMatchObject({
      amount: '400',
      category: 20,
      transaction_date: '2026-03-10T15:00:00Z',
    })
  })
})
