import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi } from './api'
import { accounts, loggedInRoutes } from './fixtures'
import { renderApp } from './render'

const card = (name: string) =>
  within(screen.getByRole('heading', { name }).closest('li')!)

describe('contas', () => {
  it('lista as contas com saldo atual, previsto e situação', async () => {
    mockApi(loggedInRoutes())
    renderApp('/contas')

    const corrente = within((await screen.findByRole('heading', { name: 'Corrente' })).closest('li')!)
    expect(corrente.getByText(/Conta corrente · Banco A/)).toBeInTheDocument()
    expect(corrente.getByText(/4\.079,65/)).toBeInTheDocument()
    expect(corrente.getByText(/Previsto: R\$\s3\.999,65/)).toBeInTheDocument()
    expect(card('Antiga').getByText(/Inativa/)).toBeInTheDocument()
  })

  it('orienta o usuário quando ainda não há contas', async () => {
    mockApi({ ...loggedInRoutes(), 'GET /accounts/': { data: [] } })
    renderApp('/contas')
    expect(
      await screen.findByText('Cadastre sua primeira conta para começar.'),
    ).toBeInTheDocument()
  })

  it('cadastra uma conta e atualiza a lista', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'POST /accounts/': { status: 201 } })
    const { user } = renderApp('/contas')

    await user.click(await screen.findByRole('button', { name: 'Nova conta' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Nova conta' }))
    await user.type(dialog.getByLabelText('Nome'), 'Carteira')
    await user.selectOptions(dialog.getByLabelText('Tipo'), 'Dinheiro físico')
    await user.clear(dialog.getByLabelText(/saldo inicial/i))
    await user.type(dialog.getByLabelText(/saldo inicial/i), '250.5')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(api.find('POST', '/accounts/')[0].data).toEqual({
      name: 'Carteira',
      type: 'cash',
      institution: '',
      initial_balance: '250.5',
      is_active: true,
    })
    expect(api.find('GET', '/accounts/').length).toBeGreaterThan(1)
  })

  it('valida o formulário antes de enviar', async () => {
    const api = mockApi(loggedInRoutes())
    const { user } = renderApp('/contas')

    await user.click(await screen.findByRole('button', { name: 'Nova conta' }))
    const dialog = within(screen.getByRole('dialog'))
    await user.clear(dialog.getByLabelText(/saldo inicial/i))
    await user.type(dialog.getByLabelText(/saldo inicial/i), '1.234')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    expect(await dialog.findByText('Informe o nome.')).toBeInTheDocument()
    expect(dialog.getByText('Informe um valor válido.')).toBeInTheDocument()
    expect(api.find('POST', '/accounts/')).toHaveLength(0)
  })

  it('mantém o formulário aberto e mostra o erro da API', async () => {
    // Formato real do backend: a unicidade ignora maiúsculas (Lower(name)),
    // então o erro não pertence a um campo específico.
    mockApi({
      ...loggedInRoutes(),
      'POST /accounts/': {
        status: 400,
        data: { non_field_errors: ['Você já possui uma conta com este nome.'] },
      },
    })
    const { user } = renderApp('/contas')

    await user.click(await screen.findByRole('button', { name: 'Nova conta' }))
    const dialog = within(screen.getByRole('dialog'))
    await user.type(dialog.getByLabelText('Nome'), 'corrente')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    expect(await dialog.findByRole('alert')).toHaveTextContent(
      'Você já possui uma conta com este nome.',
    )
    expect(dialog.getByLabelText('Nome')).toHaveValue('corrente')
  })

  it('mostra o erro de campo junto ao campo correspondente', async () => {
    mockApi({
      ...loggedInRoutes(),
      'POST /accounts/': {
        status: 400,
        data: { initial_balance: ['Certifique-se de que não haja mais de 14 dígitos.'] },
      },
    })
    const { user } = renderApp('/contas')

    await user.click(await screen.findByRole('button', { name: 'Nova conta' }))
    const dialog = within(screen.getByRole('dialog'))
    await user.type(dialog.getByLabelText('Nome'), 'Carteira')
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    const error = await dialog.findByText(/mais de 14 dígitos/)
    expect(error.closest('.field')).toContainElement(dialog.getByLabelText(/saldo inicial/i))
  })

  it('edita uma conta a partir dos dados atuais', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'PATCH /accounts/1/': { data: accounts[0] } })
    const { user } = renderApp('/contas')

    await screen.findByRole('heading', { name: 'Corrente' })
    await user.click(card('Corrente').getByRole('button', { name: 'Editar' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Editar conta' }))
    expect(dialog.getByLabelText('Nome')).toHaveValue('Corrente')
    expect(dialog.getByLabelText(/instituição/i)).toHaveValue('Banco A')

    await user.clear(dialog.getByLabelText('Nome'))
    await user.type(dialog.getByLabelText('Nome'), 'Conta principal')
    await user.click(dialog.getByLabelText('Conta ativa'))
    await user.click(dialog.getByRole('button', { name: 'Salvar' }))

    await vi.waitFor(() => expect(api.find('PATCH', '/accounts/1/')).toHaveLength(1))
    expect(api.find('PATCH', '/accounts/1/')[0].data).toMatchObject({
      name: 'Conta principal',
      is_active: false,
    })
  })

  it('só exclui após confirmação e mostra o motivo de recusa', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const api = mockApi({
      ...loggedInRoutes(),
      'DELETE /accounts/1/': {
        status: 400,
        data: {
          non_field_errors: [
            'Contas com movimentações não podem ser excluídas. Desative a conta.',
          ],
        },
      },
    })
    const { user } = renderApp('/contas')

    await screen.findByRole('heading', { name: 'Corrente' })
    await user.click(card('Corrente').getByRole('button', { name: 'Excluir' }))
    expect(api.find('DELETE', '/accounts/1/')).toHaveLength(0)

    confirm.mockReturnValue(true)
    await user.click(card('Corrente').getByRole('button', { name: 'Excluir' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Contas com movimentações não podem ser excluídas',
    )
  })

  it('permite recarregar após falha na API', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'GET /accounts/': { status: 500 } })
    const { user } = renderApp('/contas')

    await user.click(await screen.findByRole('button', { name: 'Tentar novamente' }))
    api.set('GET /accounts/', { data: accounts })
    await user.click(screen.getByRole('button', { name: 'Tentar novamente' }))
    expect(await screen.findByRole('heading', { name: 'Reserva' })).toBeInTheDocument()
  })
})

describe('reservas de metas nas contas', () => {
  it('mostra o reservado e o saldo livre, destacando reserva descoberta', async () => {
    mockApi(loggedInRoutes())
    renderApp('/contas')
    const card = within((await screen.findByRole('heading', { name: 'Reserva' })).closest('li')!)
    const line = card.getByText(/Reservado para metas/)
    expect(line).toHaveTextContent(/R\$\s1\.250,00 · Livre: -R\$\s750,00/)
    expect(line).toHaveClass('error')
    const checking = within(screen.getByRole('heading', { name: 'Corrente' }).closest('li')!)
    expect(checking.queryByText(/Reservado para metas/)).toBeNull()
  })
})
