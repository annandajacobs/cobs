import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi } from './api'
import { accounts, loggedInRoutes, visa } from './fixtures'
import { renderApp } from './render'

const lines = [
  {
    external_id: 'a',
    date: '2026-03-10',
    amount: '45.90',
    type: 'expense',
    description: 'Mercado Central',
    status: 'new',
  },
  {
    external_id: 'b',
    date: '2026-03-11',
    amount: '100.00',
    type: 'income',
    description: 'Depósito',
    status: 'possible_duplicate',
  },
  {
    external_id: 'c',
    date: '2026-03-12',
    amount: '9.00',
    type: 'expense',
    description: 'Padaria',
    status: 'imported',
  },
]

const routes = () => ({
  ...loggedInRoutes(),
  'GET /accounts/': { data: [...accounts, visa] },
  'POST /imports/ofx/preview/': { data: { lines } },
  'POST /imports/ofx/': { status: 201, data: { created: 1, skipped: 0 } },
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

  it('mostra a prévia marcando só o que é novo', async () => {
    const api = mockApi(routes())
    await readStatement()

    expect(screen.getByLabelText('Importar Mercado Central')).toBeChecked()
    expect(screen.getByLabelText('Importar Depósito')).not.toBeChecked()
    expect(screen.getByLabelText('Importar Padaria')).toBeDisabled()
    expect(screen.getByText('Possível duplicata')).toBeInTheDocument()
    expect(api.find('POST', '/imports/ofx/preview/')[0].data).toBeInstanceOf(FormData)
    expect(api.find('POST', '/imports/ofx/')).toHaveLength(0)
  })

  it('importa as linhas escolhidas com a categoria', async () => {
    const api = mockApi(routes())
    const { user } = await readStatement()

    await user.selectOptions(screen.getByLabelText('Categoria de Mercado Central'), 'Mercado')
    await user.click(screen.getByRole('button', { name: 'Importar 1 lançamento' }))

    expect(await screen.findByText(/1 lançamento importado/)).toBeInTheDocument()
    expect(api.find('POST', '/imports/ofx/')[0].data).toEqual({
      account: 1,
      lines: [
        {
          external_id: 'a',
          date: '2026-03-10',
          amount: '45.90',
          type: 'expense',
          description: 'Mercado Central',
          category: 20,
        },
      ],
    })
  })

  it('não deixa importar sem nada selecionado', async () => {
    mockApi(routes())
    const { user } = await readStatement()
    await user.click(screen.getByLabelText('Importar Mercado Central'))
    expect(screen.getByRole('button', { name: 'Importar 0 lançamentos' })).toBeDisabled()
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
