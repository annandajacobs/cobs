import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi } from './api'
import { loggedInRoutes } from './fixtures'
import { renderApp } from './render'

const row = (name: RegExp) => within(screen.getByText(name).closest('li')!)

describe('categorias', () => {
  it('agrupa as categorias por tipo e marca as inativas', async () => {
    mockApi(loggedInRoutes())
    renderApp('/categorias')

    const income = within((await screen.findByRole('heading', { name: 'Receitas' })).closest('section')!)
    const expense = within(screen.getByRole('heading', { name: 'Despesas' }).closest('section')!)
    expect(income.getByText('Salário')).toBeInTheDocument()
    expect(income.queryByText('Mercado')).not.toBeInTheDocument()
    expect(expense.getByText('Mercado')).toBeInTheDocument()
    expect(expense.getByText('Viagem (inativa)')).toBeInTheDocument()
  })

  it('cadastra uma categoria de receita', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'POST /categories/': { status: 201 } })
    const { user } = renderApp('/categorias')

    await user.click(await screen.findByRole('button', { name: 'Nova categoria' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Nova categoria' }))
    await user.type(dialog.getByLabelText('Nome'), 'Freelance')
    await user.selectOptions(dialog.getByLabelText('Tipo'), 'Receita')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(api.find('POST', '/categories/')[0].data).toEqual({
      name: 'Freelance',
      type: 'income',
      color: '#64748b',
      is_active: true,
    })
  })

  it('reativa uma categoria inativa', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'PATCH /categories/30/': { data: {} } })
    const { user } = renderApp('/categorias')

    await screen.findByText('Viagem (inativa)')
    await user.click(row(/Viagem/).getByRole('button', { name: 'Editar' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Editar categoria' }))
    expect(dialog.getByLabelText('Nome')).toHaveValue('Viagem')
    await user.click(dialog.getByLabelText('Categoria ativa'))
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(api.find('PATCH', '/categories/30/')).toHaveLength(1))
    expect(api.find('PATCH', '/categories/30/')[0].data).toEqual({
      name: 'Viagem',
      type: 'expense',
      color: '#0000ff',
      is_active: true,
    })
  })

  it('mostra a regra de negócio violada na edição', async () => {
    mockApi({
      ...loggedInRoutes(),
      'PATCH /categories/20/': {
        status: 400,
        data: { type: ['Não é possível alterar o tipo de uma categoria já utilizada.'] },
      },
    })
    const { user } = renderApp('/categorias')

    await screen.findByText('Mercado')
    await user.click(row(/Mercado/).getByRole('button', { name: 'Editar' }))
    const dialog = within(screen.getByRole('dialog'))
    await user.selectOptions(dialog.getByLabelText('Tipo'), 'Receita')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    expect(
      await dialog.findByText('Não é possível alterar o tipo de uma categoria já utilizada.'),
    ).toBeInTheDocument()
  })

  it('exclui uma categoria confirmada', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const api = mockApi({ ...loggedInRoutes(), 'DELETE /categories/10/': { status: 204 } })
    const { user } = renderApp('/categorias')

    await screen.findByText('Salário')
    await user.click(row(/Salário/).getByRole('button', { name: 'Excluir' }))
    await vi.waitFor(() => expect(api.find('DELETE', '/categories/10/')).toHaveLength(1))
  })
})
