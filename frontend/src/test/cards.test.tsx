import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi } from './api'
import { accounts, loggedInRoutes, visa } from './fixtures'
import { renderApp } from './render'

const card = (name: string) => within(screen.getByRole('heading', { name }).closest('li')!)

describe('cartões', () => {
  it('lista só os cartões e orienta quando não há nenhum', async () => {
    mockApi(loggedInRoutes())
    renderApp('/cartoes')

    expect(await screen.findByText(/Nenhum cartão cadastrado/)).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Corrente' })).not.toBeInTheDocument()
  })

  it('mostra o limite do cartão em vez do saldo e leva às faturas', async () => {
    mockApi({
      ...loggedInRoutes(),
      'GET /accounts/': { data: [...accounts, visa] },
    })
    renderApp('/cartoes')

    await screen.findByRole('heading', { name: 'Visa' })
    expect(card('Visa').getByText(/Cartão de crédito · Banco A/)).toBeInTheDocument()
    expect(card('Visa').getByText(/R\$\s550,00/)).toBeInTheDocument()
    expect(card('Visa').getByText(/Limite disponível de R\$\s1\.000,00/)).toBeInTheDocument()
    expect(card('Visa').getByRole('meter')).toHaveAttribute('aria-valuenow', '45')
    expect(card('Visa').getByText(/Fecha dia 25 · Vence dia 5/)).toBeInTheDocument()
    expect(card('Visa').queryByText(/Previsto/)).not.toBeInTheDocument()
    expect(card('Visa').getByRole('link', { name: 'Ver faturas' })).toHaveAttribute(
      'href',
      '/cartoes/4/faturas',
    )
  })

  it('cadastra um cartão com limite, fechamento e vencimento', async () => {
    const api = mockApi({
      ...loggedInRoutes(),
      'POST /accounts/': { status: 201 },
    })
    const { user } = renderApp('/cartoes')

    await user.click(await screen.findByRole('button', { name: 'Novo cartão' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Novo cartão' }))
    await user.type(dialog.getByLabelText('Nome'), 'Nubank')
    // O tipo já é cartão: não há escolha de tipo nem saldo inicial.
    expect(dialog.queryByLabelText('Tipo')).not.toBeInTheDocument()
    expect(dialog.queryByLabelText(/saldo inicial/i)).not.toBeInTheDocument()

    // Sem limite e dias, o formulário não envia.
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))
    expect(await dialog.findByText('Informe o limite.')).toBeInTheDocument()
    expect(api.find('POST', '/accounts/')).toHaveLength(0)

    await user.type(dialog.getByLabelText('Limite (R$)'), '2500')
    await user.type(dialog.getByLabelText('Dia de fechamento'), '29')
    await user.type(dialog.getByLabelText('Dia de vencimento'), '10')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))
    expect(await dialog.findByText('Use um dia de 1 a 28.')).toBeInTheDocument()

    await user.clear(dialog.getByLabelText('Dia de fechamento'))
    await user.type(dialog.getByLabelText('Dia de fechamento'), '20')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(api.find('POST', '/accounts/')[0].data).toEqual({
      name: 'Nubank',
      type: 'credit_card',
      institution: '',
      credit_limit: '2500',
      closing_day: 20,
      due_day: 10,
      is_active: true,
    })
  })
})
