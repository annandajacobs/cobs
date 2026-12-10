import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi } from './api'
import { loggedInRoutes } from './fixtures'
import { renderApp } from './render'

const card = (name: string) =>
  within(screen.getByRole('heading', { name }).closest('li')!)

describe('orçamentos', () => {
  it('mostra consumo, disponível e indicadores do mês atual', async () => {
    const api = mockApi(loggedInRoutes())
    renderApp('/orcamentos')

    await screen.findByRole('heading', { name: 'Geral' })
    expect(api.find('GET', '/budgets/')[0].params).toEqual({ month: '2026-03' })

    const general = card('Geral')
    expect(general.getByText('Dentro do limite')).toBeInTheDocument()
    expect(general.getByText(/420,35 de R\$\s2\.000,00 · 21%/)).toBeInTheDocument()
    expect(general.getByText(/Disponível: R\$\s1\.579,65/)).toBeInTheDocument()
    expect(general.getByText(/Pendentes: R\$\s80,00 · previsão de 25%/)).toBeInTheDocument()
    expect(general.getByRole('meter', { name: 'Consumo de Geral' })).toHaveAttribute(
      'aria-valuenow',
      '21',
    )

    const market = card('Mercado')
    expect(market.getByText('Limite ultrapassado')).toBeInTheDocument()
    expect(market.getByText(/Ultrapassado em R\$\s20,35/)).toBeInTheDocument()
    // A barra fica cheia, mas o valor real continua no texto.
    expect(market.getByRole('meter')).toHaveAttribute('aria-valuenow', '100')
    expect(market.getByRole('meter')).toHaveAttribute('aria-valuetext', '106,8%')
  })

  it('consulta outro mês', async () => {
    const api = mockApi(loggedInRoutes())
    renderApp('/orcamentos')
    const input = await screen.findByLabelText('Mês do orçamento')
    fireEvent.change(input, { target: { value: '2026-04' } })
    await vi.waitFor(() =>
      expect(api.find('GET', '/budgets/').at(-1)!.params).toEqual({ month: '2026-04' }),
    )
  })

  it('cria um orçamento por categoria no mês selecionado', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'POST /budgets/': { status: 201 } })
    const { user } = renderApp('/orcamentos')

    await user.click(await screen.findByRole('button', { name: 'Novo orçamento' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Novo orçamento' }))
    // Só categorias de despesa ativas.
    expect(
      dialog.getAllByRole('option').map((o) => o.textContent),
    ).toEqual(['Geral (todas as despesas)', 'Mercado'])
    await user.selectOptions(dialog.getByLabelText('Categoria'), 'Mercado')
    await user.type(dialog.getByLabelText(/Limite/), '450')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(api.find('POST', '/budgets/')[0].data).toEqual({
      month: '2026-03',
      amount: '450',
      category: 20,
    })
  })

  it('mostra a recusa de um orçamento duplicado', async () => {
    mockApi({
      ...loggedInRoutes(),
      'POST /budgets/': {
        status: 400,
        data: {
          non_field_errors: ['Já existe um orçamento para esta categoria neste mês.'],
        },
      },
    })
    const { user } = renderApp('/orcamentos')

    await user.click(await screen.findByRole('button', { name: 'Novo orçamento' }))
    const dialog = within(screen.getByRole('dialog'))
    await user.type(dialog.getByLabelText(/Limite/), '0')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))
    expect(dialog.getByText('O limite deve ser maior que zero.')).toBeInTheDocument()

    await user.clear(dialog.getByLabelText(/Limite/))
    await user.type(dialog.getByLabelText(/Limite/), '100')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))
    expect(
      await dialog.findByText('Já existe um orçamento para esta categoria neste mês.'),
    ).toBeInTheDocument()
  })

  it('edita apenas o limite', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'PATCH /budgets/2/': { data: {} } })
    const { user } = renderApp('/orcamentos')

    await screen.findByRole('heading', { name: 'Mercado' })
    await user.click(card('Mercado').getByRole('button', { name: 'Editar' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Editar orçamento' }))
    expect(dialog.queryByLabelText('Categoria')).toBeNull()
    expect(dialog.getByLabelText(/Limite/)).toHaveValue(300)
    await user.clear(dialog.getByLabelText(/Limite/))
    await user.type(dialog.getByLabelText(/Limite/), '350')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() =>
      expect(api.find('PATCH', '/budgets/2/')[0]?.data).toEqual({ amount: '350' }),
    )
  })

  it('copia os orçamentos do mês anterior e informa quando não há', async () => {
    const api = mockApi({
      ...loggedInRoutes(),
      'GET /budgets/': { data: [] },
      'POST /budgets/copy/': {
        status: 400,
        data: { non_field_errors: ['Não há orçamentos no mês anterior para copiar.'] },
      },
    })
    const { user } = renderApp('/orcamentos')

    expect(
      await screen.findByText('Nenhum orçamento definido para este mês.'),
    ).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Copiar do mês anterior' }))
    expect(
      await screen.findByText('Não há orçamentos no mês anterior para copiar.'),
    ).toBeInTheDocument()
    expect(api.find('POST', '/budgets/copy/')[0].data).toEqual({ month: '2026-03' })
  })
})
