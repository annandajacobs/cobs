import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { mockApi } from './api'
import { loggedInRoutes } from './fixtures'
import { renderApp } from './render'

const item = (id: number, description: string, extra = {}) => ({
  id,
  transaction_date: '2026-12-10T15:00:00Z',
  description,
  type: 'expense',
  amount: '30.00',
  account_name: 'Corrente',
  category: null,
  new_category: null,
  ...extra,
})

const items = [
  item(1, 'Mercado Bom Preço', { category: 20 }),
  item(2, 'Petz', { new_category: 'Pets' }),
  item(3, 'Pix João'),
]

const routes = (reply: object) => ({
  ...loggedInRoutes(),
  'GET /assistant/': { data: { enabled: true } },
  'POST /assistant/categorize-transactions/': reply,
  'POST /transactions/bulk-categorize/': {
    data: { updated: 2, failed: [], not_found: 0 },
  },
})

async function open() {
  const view = renderApp('/movimentacoes')
  await view.user.click(await screen.findByRole('button', { name: 'Categorizar com IA' }))
  return view
}

describe('categorizar movimentações com IA', () => {
  it('não aparece com o assistente desligado', async () => {
    mockApi(loggedInRoutes())
    renderApp('/movimentacoes')
    await screen.findByRole('button', { name: 'Nova movimentação' })
    expect(screen.queryByRole('button', { name: 'Categorizar com IA' })).not.toBeInTheDocument()
  })

  it('avisa o que é enviado e só chama a IA quando pedido', async () => {
    const api = mockApi(routes({ data: { items, total: 3 } }))
    await open()
    const dialog = screen.getByRole('dialog', { name: 'Categorizar com IA' })
    expect(
      within(dialog).getByText(/Datas, contas, seu nome e e-mail não são enviados/),
    ).toBeInTheDocument()
    expect(api.find('POST', '/assistant/categorize-transactions/')).toHaveLength(0)
  })

  it('mostra as sugestões para revisão e aplica as escolhidas', async () => {
    const api = mockApi(routes({ data: { items, total: 5 } }))
    const { user } = await open()
    await user.click(screen.getByRole('button', { name: 'Buscar sugestões' }))

    expect(
      await screen.findByText(
        /A IA sugeriu categoria para 2 de 3 movimentações, com 1 categoria nova/,
      ),
    ).toBeInTheDocument()
    expect(screen.getByText(/as 3 mais recentes de 5/)).toBeInTheDocument()
    expect(screen.getByLabelText('Categoria de Mercado Bom Preço')).toHaveValue('20')
    expect(screen.getByLabelText('Categoria de Petz')).toHaveValue('new:Pets')
    expect(screen.getByLabelText('Categoria de Pix João')).toHaveValue('')
    expect(screen.getAllByTitle('Sugerida pela IA')).toHaveLength(2)

    // O usuário aproveita a categoria nova numa linha sem sugestão.
    await user.selectOptions(screen.getByLabelText('Categoria de Pix João'), 'Pets (nova)')
    expect(screen.getAllByTitle('Sugerida pela IA')).toHaveLength(2)
    await user.selectOptions(
      screen.getByLabelText('Categoria de Mercado Bom Preço'),
      'Sem categoria',
    )
    await user.click(screen.getByRole('button', { name: 'Aplicar 2 categorias' }))

    expect(await screen.findByText('2 movimentações categorizadas.')).toBeInTheDocument()
    expect(api.find('POST', '/transactions/bulk-categorize/')[0].data).toEqual({
      items: [
        { id: 2, new_category: 'Pets' },
        { id: 3, new_category: 'Pets' },
      ],
    })
  })

  it('avisa quando não há nada sem categoria', async () => {
    mockApi(routes({ data: { items: [], total: 0 } }))
    const { user } = await open()
    await user.click(screen.getByRole('button', { name: 'Buscar sugestões' }))
    expect(
      await screen.findByText('Todas as suas movimentações já têm categoria.'),
    ).toBeInTheDocument()
  })

  it('mostra o erro da IA e permite tentar de novo', async () => {
    mockApi(
      routes({
        status: 503,
        data: { detail: 'O assistente atingiu o limite de uso. Tente novamente mais tarde.' },
      }),
    )
    const { user } = await open()
    await user.click(screen.getByRole('button', { name: 'Buscar sugestões' }))
    expect(await screen.findByText(/atingiu o limite de uso/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Buscar sugestões' })).toBeEnabled()
  })

  it('lista as movimentações que não puderam ser alteradas', async () => {
    mockApi({
      ...routes({ data: { items, total: 3 } }),
      'POST /transactions/bulk-categorize/': {
        data: {
          updated: 1,
          failed: [{ id: 2, description: 'Petz', reason: 'Esta movimentação já tem categoria.' }],
          not_found: 0,
        },
      },
    })
    const { user } = await open()
    await user.click(screen.getByRole('button', { name: 'Buscar sugestões' }))
    await user.click(await screen.findByRole('button', { name: 'Aplicar 2 categorias' }))
    expect(await screen.findByText('1 movimentação categorizada.')).toBeInTheDocument()
    expect(screen.getByText('Petz: Esta movimentação já tem categoria.')).toBeInTheDocument()
  })
})
