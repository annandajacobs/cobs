import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi } from './api'
import { accounts, loggedInRoutes, purchases, transactions, visa } from './fixtures'
import { renderApp } from './render'

const card = () => within(screen.getByRole('heading', { name: 'Geladeira' }).closest('li')!)

const installment = (n: number, status: 'paid' | 'pending', amount: string) => ({
  ...transactions[0],
  id: 200 + n,
  description: `Geladeira (${n}/3)`,
  amount,
  status,
  installment_purchase: 9,
  installment_number: n,
  installment_count: 3,
})

describe('compras parceladas', () => {
  it('acompanha parcelas pagas e pendentes', async () => {
    mockApi(loggedInRoutes())
    renderApp('/parcelamentos')

    await screen.findByRole('heading', { name: 'Geladeira' })
    expect(card().getByText(/1\.000,00 em 3x · Corrente · Mercado/)).toBeInTheDocument()
    expect(card().getByText(/1 de 3 pagas · R\$\s333,34/)).toBeInTheDocument()
    expect(
      card().getByText(/2 pendentes \(R\$\s666,66\) · próxima em 10\/03\/2026/),
    ).toBeInTheDocument()
    expect(card().getByRole('meter')).toHaveAttribute('aria-valuenow', '33')
  })

  it('mostra a divisão dos centavos e envia a compra', async () => {
    const api = mockApi({
      ...loggedInRoutes(),
      'POST /installments/': { status: 201 },
    })
    const { user } = renderApp('/parcelamentos')

    await user.click(await screen.findByRole('button', { name: 'Nova compra parcelada' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Nova compra parcelada' }))
    await user.type(dialog.getByLabelText('Descrição'), 'Notebook')
    await user.type(dialog.getByLabelText(/Valor total/), '1000')
    await user.clear(dialog.getByLabelText('Quantidade de parcelas'))
    await user.type(dialog.getByLabelText('Quantidade de parcelas'), '3')
    expect(dialog.getByRole('status')).toHaveTextContent(/1x de R\$\s333,34 e 2x de R\$\s333,33/)
    await user.selectOptions(dialog.getByLabelText('Conta ou cartão'), 'Corrente')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(api.find('POST', '/installments/')[0].data).toEqual({
      description: 'Notebook',
      total_amount: '1000',
      installment_count: 3,
      first_due_date: '2026-03-15',
      account: 1,
      category: null,
    })
  })

  it('exige ao menos um centavo por parcela', async () => {
    const api = mockApi(loggedInRoutes())
    const { user } = renderApp('/parcelamentos')

    await user.click(await screen.findByRole('button', { name: 'Nova compra parcelada' }))
    const dialog = within(screen.getByRole('dialog'))
    await user.type(dialog.getByLabelText('Descrição'), 'Chiclete')
    await user.type(dialog.getByLabelText(/Valor total/), '0.02')
    await user.clear(dialog.getByLabelText('Quantidade de parcelas'))
    await user.type(dialog.getByLabelText('Quantidade de parcelas'), '3')
    await user.selectOptions(dialog.getByLabelText('Conta ou cartão'), 'Corrente')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    expect(
      dialog.getByText('O valor total deve permitir ao menos R$ 0,01 por parcela.'),
    ).toBeInTheDocument()
    expect(api.find('POST', '/installments/')).toHaveLength(0)
  })

  it('lista as parcelas e paga uma pendente', async () => {
    const api = mockApi({
      ...loggedInRoutes(),
      'GET /installments/9/': {
        data: {
          ...purchases[0],
          installments: [
            installment(1, 'paid', '333.34'),
            installment(2, 'pending', '333.33'),
            installment(3, 'pending', '333.33'),
          ],
        },
      },
      'PATCH /transactions/202/': { data: {} },
    })
    const { user } = renderApp('/parcelamentos')

    await screen.findByRole('heading', { name: 'Geladeira' })
    await user.click(card().getByRole('button', { name: 'Parcelas' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Parcelas: Geladeira' }))
    const second = within(
      (await dialog.findByRole('cell', { name: 'Geladeira (2/3)' })).closest('tr')!,
    )
    expect(
      within(dialog.getByRole('cell', { name: 'Geladeira (1/3)' }).closest('tr')!).queryByRole(
        'button',
      ),
    ).toBeNull()
    await user.click(second.getByRole('button', { name: 'Pagar' }))
    await vi.waitFor(() =>
      expect(api.find('PATCH', '/transactions/202/')[0]?.data).toEqual({
        status: 'paid',
      }),
    )
  })

  it('cancela as parcelas restantes após confirmação', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const api = mockApi({
      ...loggedInRoutes(),
      'POST /installments/9/cancel/': { data: { cancelled: 2 } },
    })
    const { user } = renderApp('/parcelamentos')

    await screen.findByRole('heading', { name: 'Geladeira' })
    await user.click(card().getByRole('button', { name: 'Cancelar restantes' }))
    await vi.waitFor(() => expect(api.find('POST', '/installments/9/cancel/')).toHaveLength(1))
  })

  it('mostra por que uma compra com parcelas pagas não pode ser excluída', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    mockApi({
      ...loggedInRoutes(),
      'DELETE /installments/9/': {
        status: 400,
        data: {
          non_field_errors: ['Esta compra possui parcelas pagas. Cancele as parcelas restantes.'],
        },
      },
    })
    const { user } = renderApp('/parcelamentos')

    await screen.findByRole('heading', { name: 'Geladeira' })
    await user.click(card().getByRole('button', { name: 'Excluir' }))
    expect(await screen.findByText(/possui parcelas pagas/)).toBeInTheDocument()
  })
  it('no cartão, pede a data da compra e explica o efeito no limite', async () => {
    const api = mockApi({
      ...loggedInRoutes(),
      'GET /accounts/': { data: [...accounts, visa] },
      'POST /installments/': { status: 201 },
    })
    const { user } = renderApp('/parcelamentos')

    await user.click(await screen.findByRole('button', { name: 'Nova compra parcelada' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Nova compra parcelada' }))
    expect(dialog.getByLabelText('Vencimento da primeira parcela')).toBeInTheDocument()

    await user.selectOptions(
      dialog.getByLabelText('Conta ou cartão'),
      dialog.getByRole('option', { name: /Visa/ }),
    )
    expect(dialog.getByLabelText('Data da compra')).toBeInTheDocument()
    expect(dialog.queryByLabelText('Vencimento da primeira parcela')).not.toBeInTheDocument()
    expect(dialog.getByText(/limite livre R\$\s550,00/)).toBeInTheDocument()
    expect(dialog.getByText(/consome o limite agora/)).toBeInTheDocument()

    await user.type(dialog.getByLabelText('Descrição'), 'Notebook')
    await user.type(dialog.getByLabelText(/Valor total/), '300')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(api.find('POST', '/installments/')[0].data).toMatchObject({
      account: 4,
      total_amount: '300',
    })
  })
})
