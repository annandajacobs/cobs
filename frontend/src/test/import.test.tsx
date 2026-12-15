import { fireEvent, screen, within } from '@testing-library/react'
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
  refunds: [],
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
  'POST /imports/preview/': { data: { lines } },
  'POST /imports/': { status: 201, data: { created: 3, matched: 1, skipped: 0 } },
})

async function readStatement() {
  const view = renderApp('/movimentacoes/importar')
  const select = await screen.findByLabelText('Conta')
  await view.user.selectOptions(select, 'Corrente')
  await view.user.upload(
    screen.getByLabelText('Arquivo OFX ou CSV'),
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

  it('oferece contas e cartões ativos', async () => {
    mockApi(routes())
    renderApp('/movimentacoes/importar')
    const select = within(await screen.findByLabelText('Conta'))
    expect(select.getByRole('option', { name: 'Corrente' })).toBeInTheDocument()
    expect(select.getByRole('option', { name: 'Visa (cartão)' })).toBeInTheDocument()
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
    expect(api.find('POST', '/imports/preview/')[0].data).toBeInstanceOf(FormData)
    expect(api.find('POST', '/imports/')).toHaveLength(0)
  })

  it('envia cada linha com os dados da sua ação', async () => {
    const api = mockApi(routes())
    const { user } = await readStatement()

    await user.click(screen.getByRole('button', { name: 'Confirmar 4 linhas' }))

    expect(await screen.findByText(/3 lançamentos criados, 1 conciliados/)).toBeInTheDocument()
    const sent = api.find('POST', '/imports/')[0].data as {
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

    await vi.waitFor(() => expect(api.find('POST', '/imports/')).toHaveLength(1))
    const sent = api.find('POST', '/imports/')[0].data as { lines: unknown[] }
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
      'POST /imports/preview/': {
        status: 400,
        data: { file: ['O arquivo não parece ser um extrato OFX.'] },
      },
    })
    const { user } = renderApp('/movimentacoes/importar')
    await user.selectOptions(await screen.findByLabelText('Conta'), 'Corrente')
    await user.upload(screen.getByLabelText('Arquivo OFX ou CSV'), new File(['x'], 'x.ofx'))
    await user.click(screen.getByRole('button', { name: 'Ler extrato' }))

    await vi.waitFor(() =>
      expect(screen.getByText('O arquivo não parece ser um extrato OFX.')).toBeInTheDocument(),
    )
  })

  it('no cartão, pede a escolha para um crédito e envia a fatura do arquivo', async () => {
    const api = mockApi({
      ...routes(),
      'POST /imports/preview/': {
        data: {
          lines: [
            {
              ...base,
              external_id: 'p',
              date: '2026-03-10',
              amount: '80.00',
              type: 'income',
              description: 'Pagamento recebido',
              suggested_action: null,
            },
            {
              ...base,
              external_id: 'r',
              date: '2026-03-12',
              amount: '30.00',
              type: 'income',
              description: 'Estorno Loja',
              suggested_action: 'refund',
              refunds: [{ id: 9, description: 'Loja', date: '2026-03-01', amount: '80.00' }],
            },
          ],
        },
      },
    })
    const { user } = renderApp('/movimentacoes/importar')
    await user.selectOptions(await screen.findByLabelText('Conta'), 'Visa (cartão)')
    fireEvent.change(screen.getByLabelText('Fatura do arquivo (opcional)'), {
      target: { value: '2026-03' },
    })
    await user.upload(screen.getByLabelText('Arquivo OFX ou CSV'), new File(['<OFX>'], 'f.ofx'))
    await user.click(screen.getByRole('button', { name: 'Ler extrato' }))

    const payment = await screen.findByLabelText('O que fazer com Pagamento recebido')
    expect(payment).toHaveValue('')
    expect(screen.getByLabelText('Importar Pagamento recebido')).not.toBeChecked()
    expect(within(payment).queryByRole('option', { name: /Criar/ })).not.toBeInTheDocument()
    expect(screen.getByLabelText('O que fazer com Estorno Loja')).toHaveValue('refund:9')

    await user.click(screen.getByLabelText('Importar Pagamento recebido'))
    expect(screen.getByRole('button', { name: 'Confirmar 2 linhas' })).toBeDisabled()
    await user.selectOptions(payment, 'Pagamento feito por Corrente')
    await user.click(screen.getByRole('button', { name: 'Confirmar 2 linhas' }))

    await vi.waitFor(() => expect(api.find('POST', '/imports/')).toHaveLength(1))
    expect(api.find('POST', '/imports/')[0].data).toMatchObject({
      account: 4,
      invoice_month: '2026-03',
      lines: [
        { action: 'transfer', counterpart: 1 },
        { action: 'refund', transaction: 9 },
      ],
    })
  })

  it('pede as colunas de um CSV não reconhecido e as envia', async () => {
    const api = mockApi({
      ...routes(),
      'POST /imports/preview/': (call) =>
        (call.data as FormData).get('date_column')
          ? { data: { lines } }
          : {
              status: 400,
              data: {
                file: ['Colunas do CSV não reconhecidas.'],
                columns: ['Quando', 'Quanto', 'Onde'],
              },
            },
    })
    const { user } = renderApp('/movimentacoes/importar')
    await user.selectOptions(await screen.findByLabelText('Conta'), 'Corrente')
    await user.upload(screen.getByLabelText('Arquivo OFX ou CSV'), new File(['a'], 'e.csv'))
    await user.click(screen.getByRole('button', { name: 'Ler extrato' }))

    await user.selectOptions(await screen.findByLabelText('Coluna da data'), 'Quando')
    await user.selectOptions(screen.getByLabelText('Coluna do valor'), 'Quanto')
    await user.selectOptions(screen.getByLabelText('Coluna da descrição'), 'Onde')
    await user.click(screen.getByRole('button', { name: 'Ler extrato' }))

    expect(await screen.findByText('Mercado Central')).toBeInTheDocument()
    const sent = api.find('POST', '/imports/preview/').at(-1)!.data as FormData
    expect(sent.get('amount_column')).toBe('Quanto')
  })
})

describe('categorias sugeridas pela IA', () => {
  const extra = [
    { ...base, external_id: 'f', date: '2026-03-15', amount: '80.00', description: 'Petz' },
    { ...base, external_id: 'g', date: '2026-03-16', amount: '23.50', description: 'Uber' },
  ]
  const aiRoutes = (categorize: Parameters<typeof mockApi>[0][string]) => ({
    ...routes(),
    'GET /assistant/': { data: { enabled: true } },
    'POST /imports/preview/': { data: { lines: [...lines, ...extra] } },
    'POST /assistant/categorize/': categorize,
  })

  it('não aparece com o assistente desligado', async () => {
    mockApi({ ...routes(), 'POST /imports/preview/': { data: { lines: [...lines, ...extra] } } })
    await readStatement()
    expect(screen.queryByRole('button', { name: /Sugerir categorias/ })).not.toBeInTheDocument()
  })

  it('envia só as linhas sem categoria e as preenche, marcando as sugestões', async () => {
    const api = mockApi(
      aiRoutes({
        data: {
          suggestions: [
            { category: null, new_category: 'Pets' },
            { category: 20, new_category: null },
          ],
        },
      }),
    )
    const { user } = await readStatement()
    expect(screen.getByText(/só a descrição, o tipo e o valor das 2 linhas/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Sugerir categorias com IA' }))

    expect(
      await screen.findByText(
        'A IA sugeriu categoria para 2 de 2 linhas, com 1 categoria nova. Confira antes de confirmar.',
      ),
    ).toBeInTheDocument()
    expect(api.find('POST', '/assistant/categorize/')[0].data).toEqual({
      lines: [
        { description: 'Petz', type: 'expense', amount: '80.00' },
        { description: 'Uber', type: 'expense', amount: '23.50' },
      ],
    })
    expect(screen.getByLabelText('Categoria de Petz')).toHaveValue('new:Pets')
    expect(screen.getByLabelText('Categoria de Uber')).toHaveValue('20')
    expect(screen.getAllByTitle('Sugerida pela IA')).toHaveLength(2)
    // A categoria nova pode ser escolhida em outras linhas.
    expect(
      within(screen.getByLabelText('Categoria de Mercado Central')).getByRole('option', {
        name: 'Pets (nova)',
      }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Sugerir categorias/ })).not.toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Categoria de Uber'), 'Sem categoria')
    expect(screen.getAllByTitle('Sugerida pela IA')).toHaveLength(1)
    // Linhas já enviadas não são oferecidas de novo.
    expect(screen.queryByRole('button', { name: /Sugerir categorias/ })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Confirmar 6 linhas' }))
    await vi.waitFor(() => expect(api.find('POST', '/imports/')).toHaveLength(1))
    const sent = api.find('POST', '/imports/')[0].data as { lines: Record<string, unknown>[] }
    expect(sent.lines.slice(-2)).toEqual([
      expect.objectContaining({ external_id: 'f', category: null, new_category: 'Pets' }),
      expect.objectContaining({ external_id: 'g', category: null }),
    ])
    expect(sent.lines.at(-1)).not.toHaveProperty('new_category')
  })

  it('mostra o erro da IA sem mexer nas categorias', async () => {
    mockApi(
      aiRoutes({
        status: 503,
        data: { detail: 'O assistente atingiu o limite de uso. Tente novamente mais tarde.' },
      }),
    )
    const { user } = await readStatement()
    await user.click(screen.getByRole('button', { name: 'Sugerir categorias com IA' }))

    expect(await screen.findByText(/atingiu o limite de uso/)).toBeInTheDocument()
    expect(screen.getByLabelText('Categoria de Petz')).toHaveValue('')
    expect(screen.queryByTitle('Sugerida pela IA')).not.toBeInTheDocument()
    // Depois de uma falha, dá para tentar de novo.
    expect(screen.getByRole('button', { name: 'Sugerir categorias com IA' })).toBeEnabled()
  })
})
