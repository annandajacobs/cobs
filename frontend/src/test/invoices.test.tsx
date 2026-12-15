import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi } from './api'
import { accounts, invoices, loggedInRoutes, transactions, visa } from './fixtures'
import { renderApp } from './render'

const routes = () => ({
  ...loggedInRoutes(),
  'GET /accounts/': { data: [...accounts, visa] },
  'GET /accounts/4/invoices/': { data: invoices },
})

const invoice = (title: string) =>
  within(screen.getByRole('heading', { name: title }).closest('li')!)

describe('faturas do cartão', () => {
  it('lista as faturas com situação, datas e valores', async () => {
    mockApi(routes())
    renderApp('/cartoes/4/faturas')

    await screen.findByRole('heading', { name: 'Fatura de abr/26' })
    expect(screen.getByRole('heading', { name: /Faturas: Visa/ })).toBeInTheDocument()
    expect(screen.getByText(/Limite disponível R\$\s550,00 de R\$\s1\.000,00/)).toBeInTheDocument()

    const april = invoice('Fatura de abr/26')
    expect(april.getByText('Aberta')).toBeInTheDocument()
    expect(april.getByText(/Fecha em 25\/04\/2026 · Vence em 05\/05\/2026/)).toBeInTheDocument()

    const march = invoice('Fatura de mar/26')
    expect(march.getByText('Vencida')).toBeInTheDocument()
    expect(march.getByText(/2 compras · Falta: R\$\s250,00/)).toBeInTheDocument()

    const february = invoice('Fatura de fev/26')
    expect(february.getByText('Paga')).toBeInTheDocument()
    expect(february.getByText(/Pago: R\$\s120,00/)).toBeInTheDocument()
    expect(february.queryByRole('button', { name: 'Pagar fatura' })).not.toBeInTheDocument()
  })

  it('mostra as compras da fatura', async () => {
    mockApi({
      ...routes(),
      'GET /accounts/4/invoices/2026-03/': {
        data: {
          ...invoices[1],
          charges: [
            {
              ...transactions[0],
              description: 'Notebook (1/3)',
              invoice_month: '2026-03-01',
            },
          ],
          payments: [],
        },
      },
    })
    const { user } = renderApp('/cartoes/4/faturas')

    await screen.findByRole('heading', { name: 'Fatura de mar/26' })
    await user.click(invoice('Fatura de mar/26').getByRole('button', { name: 'Ver compras' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Fatura de mar/26' }))
    expect(await dialog.findByText('Notebook (1/3)')).toBeInTheDocument()
    expect(dialog.getByText('Fatura mar/26')).toBeInTheDocument()
  })

  it('paga o valor restante com uma conta', async () => {
    const api = mockApi({
      ...routes(),
      'POST /accounts/4/invoices/2026-03/pay/': { status: 201 },
    })
    const { user } = renderApp('/cartoes/4/faturas')

    await screen.findByRole('heading', { name: 'Fatura de mar/26' })
    await user.click(invoice('Fatura de mar/26').getByRole('button', { name: 'Pagar fatura' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Pagar fatura' }))
    expect(dialog.getByText(/R\$\s250,00/)).toBeInTheDocument()
    expect(dialog.getByText(/não uma nova despesa/)).toBeInTheDocument()
    // Cartões e contas inativas não pagam fatura.
    expect(dialog.queryByRole('option', { name: /Visa/ })).not.toBeInTheDocument()
    expect(dialog.queryByRole('option', { name: /Antiga/ })).not.toBeInTheDocument()

    await user.click(dialog.getByRole('button', { name: 'Pagar fatura' }))
    expect(await dialog.findByText('Selecione a conta que paga.')).toBeInTheDocument()
    expect(api.find('POST', '/accounts/4/invoices/2026-03/pay/')).toHaveLength(0)

    await user.selectOptions(dialog.getByLabelText('Conta que paga'), dialog.getByRole('option', { name: /Corrente/ }))
    await user.click(dialog.getByRole('button', { name: 'Pagar fatura' }))

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const [payment] = api.find('POST', '/accounts/4/invoices/2026-03/pay/')
    expect(payment.data).toMatchObject({ account: 1 })
    expect(payment.data).toHaveProperty('payment_date')
  })

  it('mostra o erro da API ao pagar', async () => {
    mockApi({
      ...routes(),
      'POST /accounts/4/invoices/2026-03/pay/': {
        status: 400,
        data: ['Esta fatura não tem valor a pagar.'],
      },
    })
    const { user } = renderApp('/cartoes/4/faturas')

    await screen.findByRole('heading', { name: 'Fatura de mar/26' })
    await user.click(invoice('Fatura de mar/26').getByRole('button', { name: 'Pagar fatura' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Pagar fatura' }))
    await user.selectOptions(dialog.getByLabelText('Conta que paga'), dialog.getByRole('option', { name: /Corrente/ }))
    await user.click(dialog.getByRole('button', { name: 'Pagar fatura' }))

    expect(await dialog.findByText('Esta fatura não tem valor a pagar.')).toBeInTheDocument()
  })
})
