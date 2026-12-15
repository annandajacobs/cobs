import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi, page } from './api'
import { loggedInRoutes, transactions } from './fixtures'
import { renderApp } from './render'

const installment = {
  ...transactions[0],
  id: 102,
  description: 'Geladeira (2/3)',
  status: 'pending' as const,
  installment_purchase: 9,
  installment_number: 2,
  installment_count: 3,
}

const routes = () => ({
  ...loggedInRoutes(),
  'GET /transactions/': { data: page([...transactions, installment]) },
  'POST /transactions/bulk-delete/': { data: { deleted: 2, failed: [], not_found: 0 } },
})

const selectAll = () => screen.getByRole('checkbox', { name: 'Selecionar todas desta página' })

describe('exclusão em lote', () => {
  it('seleciona a página toda, menos parcelas, e exclui após confirmar', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const api = mockApi(routes())
    const { user } = renderApp('/movimentacoes')

    await screen.findByRole('cell', { name: 'Compras do mês' })
    expect(screen.queryByRole('checkbox', { name: /Geladeira/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /Excluir selecionadas/ })).toBeNull()

    await user.click(selectAll())
    expect(screen.getByRole('checkbox', { name: 'Selecionar "Compras do mês"' })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: 'Selecionar "Guardar"' })).toBeChecked()
    expect(screen.getByText('2 selecionadas')).toBeInTheDocument()

    // Cancelar a confirmação não envia nada.
    await user.click(screen.getByRole('button', { name: /Excluir selecionadas/ }))
    expect(confirm).toHaveBeenCalledWith(
      'Excluir 2 movimentações? Esta ação não pode ser desfeita.',
    )
    expect(api.find('POST', '/transactions/bulk-delete/')).toHaveLength(0)

    confirm.mockReturnValue(true)
    await user.click(screen.getByRole('button', { name: /Excluir selecionadas/ }))

    expect(await screen.findByText('2 movimentações excluídas.')).toBeInTheDocument()
    expect(api.find('POST', '/transactions/bulk-delete/')[0].data).toEqual({ ids: [100, 101] })
    expect(selectAll()).not.toBeChecked()
  })

  it('marca a seleção parcial e mostra o que não pôde ser excluído', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const api = mockApi(routes())
    api.set('POST /transactions/bulk-delete/', {
      data: {
        deleted: 0,
        failed: [
          {
            id: 100,
            description: 'Compras do mês',
            reason: 'Esta despesa possui estornos. Exclua ou cancele os estornos antes.',
          },
        ],
        not_found: 0,
      },
    })
    const { user } = renderApp('/movimentacoes')

    await user.click(await screen.findByRole('checkbox', { name: 'Selecionar "Compras do mês"' }))
    expect(selectAll()).toHaveProperty('indeterminate', true)
    expect(screen.getByText('1 selecionada')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Excluir selecionadas/ }))

    const notice = within(await screen.findByRole('status'))
    expect(notice.getByText('0 movimentações excluídas.')).toBeInTheDocument()
    expect(notice.getByText('1 não pôde ser excluída:')).toBeInTheDocument()
    expect(notice.getByText(/possui estornos/)).toBeInTheDocument()
  })

  it('limpa a seleção ao trocar de filtro', async () => {
    mockApi(routes())
    const { user } = renderApp('/movimentacoes')

    await user.click(await screen.findByRole('checkbox', { name: 'Selecionar "Guardar"' }))
    await user.selectOptions(screen.getByLabelText('Tipo'), 'Despesa')

    expect(await screen.findByRole('checkbox', { name: 'Selecionar "Guardar"' })).not.toBeChecked()
    expect(screen.queryByText(/selecionada/)).toBeNull()
  })
})
