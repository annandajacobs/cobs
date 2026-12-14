import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi } from './api'
import { accounts, loggedInRoutes, visa } from './fixtures'
import { renderApp } from './render'

const base = {
  type: 'expense',
  status: 'new',
  suggested_action: 'create',
  match: null,
  invoice: null,
  suggested_category: null,
  suggested_account: null,
}

const lines = [
  {
    ...base,
    external_id: 'a',
    date: '2026-03-10',
    amount: '45.90',
    description: 'Mercado Central',
    suggested_category: 20,
  },
  {
    ...base,
    external_id: 'b',
    date: '2026-03-11',
    amount: '120.00',
    description: 'Debito Luz',
    status: 'match',
    suggested_action: 'match',
    match: { id: 7, description: 'Luz', date: '2026-03-10', status: 'pending' },
  },
  {
    ...base,
    external_id: 'c',
    date: '2026-03-12',
    amount: '9.00',
    description: 'Padaria',
    status: 'imported',
  },
  {
    ...base,
    external_id: 'd',
    date: '2026-03-13',
    amount: '300.00',
    description: 'Pagto Fatura',
    suggested_action: 'invoice',
    invoice: { card: 4, card_name: 'Visa', month: '2026-03' },
  },
  {
    ...base,
    external_id: 'e',
    date: '2026-03-14',
    amount: '50.00',
    description: 'Aplicacao',
    suggested_action: 'transfer',
    suggested_account: 2,
  },
]

const routes = () => ({
  ...loggedInRoutes(),
  'GET /accounts/': { data: [...accounts, visa] },
  'POST /imports/ofx/preview/': { data: { lines } },
  'POST /imports/ofx/': { status: 201, data: { created: 3, matched: 1, skipped: 0 } },
})

async function readStatement() {
  const view = renderApp('/movimentacoes/importar')
  const select = await screen.findByLabelText('Conta')
  await view.user.selectOptions(select, 'Corrente')
  await view.user.upload(
    screen.getByLabelText('Arquivo OFX'),
    new File(['<OFX>'], 'extrato.ofx'),
  )
  await view.user.click(screen.getByRole('button', { name: 'Ler extrato' }))
  await screen.findByText('Mercado Central')
  return view
}

describe('importação de extrato', () => {
  it('é aberta a partir das movimentações', async () => {
    mockApi(loggedInRoutes())
    renderApp('/movimentacoes')
    expect(await screen.findByRole('link', { name: 'Importar extrato' })).toHaveAttribute(
      'href',
      '/movimentacoes/importar',
    )
  })

  it('só oferece contas que não são cartão nem inativas', async () => {
    mockApi(routes())
    renderApp('/movimentacoes/importar')
    const select = within(await screen.findByLabelText('Conta'))
    expect(select.getByRole('option', { name: 'Corrente' })).toBeInTheDocument()
    expect(select.queryByRole('option', { name: 'Visa' })).not.toBeInTheDocument()
    expect(select.queryByRole('option', { name: 'Antiga' })).not.toBeInTheDocument()
  })

  it('mostra a prévia com as sugestões, sem gravar nada', async () => {
    const api = mockApi(routes())
    await readStatement()

    expect(screen.getByLabelText('Importar Mercado Central')).toBeChecked()
    expect(screen.getByLabelText('Importar Padaria')).toBeDisabled()
    expect(screen.getByText('Pendente prevista')).toBeInTheDocument()
    expect(screen.getByLabelText('Categoria de Mercado Central')).toHaveValue('20')
    expect(screen.getByLabelText('O que fazer com Debito Luz')).toHaveValue('match')
    expect(screen.getByLabelText('Categoria de Debito Luz')).toBeDisabled()
    expect(screen.getByLabelText('O que fazer com Pagto Fatura')).toHaveValue('invoice')
    expect(screen.getByLabelText('O que fazer com Aplicacao')).toHaveValue('transfer:2')
    expect(api.find('POST', '/imports/ofx/preview/')[0].data).toBeInstanceOf(FormData)
    expect(api.find('POST', '/imports/ofx/')).toHaveLength(0)
  })

  it('envia cada linha com os dados da sua ação', async () => {
    const api = mockApi(routes())
    const { user } = await readStatement()

    await user.click(screen.getByRole('button', { name: 'Confirmar 4 linhas' }))

    expect(await screen.findByText(/3 lançamentos criados, 1 conciliados/)).toBeInTheDocument()
    const sent = api.find('POST', '/imports/ofx/')[0].data as {
      account: number
      lines: Record<string, unknown>[]
    }
    expect(sent.account).toBe(1)
    expect(sent.lines).toMatchObject([
      { external_id: 'a', action: 'create', category: 20 },
      { external_id: 'b', action: 'match', transaction: 7 },
      { external_id: 'd', action: 'invoice', card: 4, month: '2026-03' },
      { external_id: 'e', action: 'transfer', counterpart: 2 },
    ])
    expect(sent.lines[1]).not.toHaveProperty('category')
  })

  it('permite trocar a sugestão', async () => {
    const api = mockApi(routes())
    const { user } = await readStatement()

    await user.selectOptions(screen.getByLabelText('O que fazer com Debito Luz'), 'create')
    await user.selectOptions(screen.getByLabelText('Categoria de Debito Luz'), 'Mercado')
    await user.click(screen.getByRole('button', { name: 'Confirmar 4 linhas' }))

    await vi.waitFor(() => expect(api.find('POST', '/imports/ofx/')).toHaveLength(1))
    const sent = api.find('POST', '/imports/ofx/')[0].data as { lines: unknown[] }
    expect(sent.lines[1]).toMatchObject({ action: 'create', category: 20 })
  })

  it('não deixa confirmar sem nada selecionado', async () => {
    mockApi(routes())
    const { user } = await readStatement()
    for (const name of ['Mercado Central', 'Debito Luz', 'Pagto Fatura', 'Aplicacao']) {
      await user.click(screen.getByLabelText(`Importar ${name}`))
    }
    expect(screen.getByRole('button', { name: 'Confirmar 0 linhas' })).toBeDisabled()
  })

  it('mostra o erro do arquivo devolvido pela API', async () => {
    mockApi({
      ...routes(),
      'POST /imports/ofx/preview/': {
        status: 400,
        data: { file: ['O arquivo não parece ser um extrato OFX.'] },
      },
    })
    const { user } = renderApp('/movimentacoes/importar')
    await user.selectOptions(await screen.findByLabelText('Conta'), 'Corrente')
    await user.upload(screen.getByLabelText('Arquivo OFX'), new File(['x'], 'x.ofx'))
    await user.click(screen.getByRole('button', { name: 'Ler extrato' }))

    await vi.waitFor(() =>
      expect(screen.getByText('O arquivo não parece ser um extrato OFX.')).toBeInTheDocument(),
    )
  })
})
