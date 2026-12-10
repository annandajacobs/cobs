import { screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { mockApi } from './api'
import { loggedInRoutes } from './fixtures'
import { renderApp, USER } from './render'

const anonymous = () => ({
  ...loggedInRoutes(),
  'GET /auth/me/': { status: 401, data: { detail: 'Não autenticado.' } },
  'GET /auth/csrf/': { status: 204 },
})

describe('login', () => {
  it('redireciona visitantes para a tela de login', async () => {
    mockApi(anonymous())
    renderApp('/contas')
    expect(await screen.findByText('Entre para ver suas finanças')).toBeInTheDocument()
  })

  it('obtém o CSRF, envia as credenciais e abre o dashboard', async () => {
    const api = mockApi({ ...anonymous(), 'POST /auth/login/': { data: USER } })
    const { user } = renderApp('/entrar')

    await user.type(await screen.findByLabelText(/e-mail/i), 'ana@example.com')
    await user.type(screen.getByLabelText(/senha/i), 'segredo-123')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))

    expect(await screen.findByRole('heading', { name: 'Olá, Ana' })).toBeInTheDocument()
    const urls = api.calls.map((c) => `${c.method} ${c.url}`)
    expect(urls.indexOf('GET /auth/csrf/')).toBeLessThan(urls.indexOf('POST /auth/login/'))
    expect(api.find('POST', '/auth/login/')[0].data).toEqual({
      email: 'ana@example.com',
      password: 'segredo-123',
      first_name: '',
    })
  })

  it('mostra o erro de credenciais devolvido pela API', async () => {
    mockApi({
      ...anonymous(),
      'POST /auth/login/': {
        status: 400,
        data: { non_field_errors: ['E-mail ou senha inválidos.'] },
      },
    })
    const { user } = renderApp('/entrar')

    await user.type(await screen.findByLabelText(/e-mail/i), 'ana@example.com')
    await user.type(screen.getByLabelText(/senha/i), 'errada')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('E-mail ou senha inválidos.')
    expect(screen.getByRole('button', { name: 'Entrar' })).toBeEnabled()
  })

  it('valida os campos antes de chamar a API', async () => {
    const api = mockApi(anonymous())
    const { user } = renderApp('/entrar')

    await user.type(await screen.findByLabelText(/e-mail/i), 'não-é-email')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))

    expect(await screen.findByText('Informe um e-mail válido.')).toBeInTheDocument()
    expect(screen.getByText('Informe a senha.')).toBeInTheDocument()
    expect(api.find('POST', '/auth/login/')).toHaveLength(0)
  })

  it('avisa quando o limite de tentativas é atingido', async () => {
    mockApi({ ...anonymous(), 'POST /auth/login/': { status: 429, data: {} } })
    const { user } = renderApp('/entrar')

    await user.type(await screen.findByLabelText(/e-mail/i), 'ana@example.com')
    await user.type(screen.getByLabelText(/senha/i), 'x')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Muitas tentativas')
  })
})

describe('cadastro', () => {
  it('exige senha com pelo menos 8 caracteres', async () => {
    const api = mockApi(anonymous())
    const { user } = renderApp('/cadastro')

    await user.type(await screen.findByLabelText(/e-mail/i), 'nova@example.com')
    await user.type(screen.getByLabelText(/senha/i), 'curta')
    await user.click(screen.getByRole('button', { name: 'Criar conta' }))

    expect(await screen.findByText('Use pelo menos 8 caracteres.')).toBeInTheDocument()
    expect(api.find('POST', '/auth/register/')).toHaveLength(0)
  })

  it('mostra no campo o erro devolvido pela API', async () => {
    mockApi({
      ...anonymous(),
      'POST /auth/register/': {
        status: 400,
        data: { email: ['Já existe um usuário com este e-mail.'] },
      },
    })
    const { user } = renderApp('/cadastro')

    await user.type(await screen.findByLabelText(/e-mail/i), 'ana@example.com')
    await user.type(screen.getByLabelText(/senha/i), 'uma-senha-forte')
    await user.click(screen.getByRole('button', { name: 'Criar conta' }))

    expect(await screen.findByLabelText(/e-mail/i)).toBeInTheDocument()
    expect(screen.getByText('Já existe um usuário com este e-mail.')).toBeInTheDocument()
  })

  it('cria a conta e entra na aplicação', async () => {
    const api = mockApi({
      ...anonymous(),
      'POST /auth/register/': { status: 201, data: { ...USER, first_name: 'Nova' } },
    })
    const { user } = renderApp('/cadastro')

    await user.type(await screen.findByLabelText('Nome'), 'Nova')
    await user.type(screen.getByLabelText(/e-mail/i), 'nova@example.com')
    await user.type(screen.getByLabelText(/senha/i), 'uma-senha-forte')
    await user.click(screen.getByRole('button', { name: 'Criar conta' }))

    expect(await screen.findByRole('heading', { name: 'Olá, Nova' })).toBeInTheDocument()
    expect(api.find('POST', '/auth/register/')[0].data).toEqual({
      first_name: 'Nova',
      email: 'nova@example.com',
      password: 'uma-senha-forte',
    })
  })
})

describe('sessão', () => {
  it('encerra a sessão ao clicar em Sair', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'POST /auth/logout/': { status: 204 } })
    const { user } = renderApp('/')

    await user.click(await screen.findByRole('button', { name: 'Sair' }))

    expect(await screen.findByText('Entre para ver suas finanças')).toBeInTheDocument()
    expect(api.find('POST', '/auth/logout/')).toHaveLength(1)
  })

  it('volta ao login quando a sessão expira durante o uso', async () => {
    mockApi({ ...loggedInRoutes(), 'GET /accounts/': { status: 401, data: {} } })
    renderApp('/contas')
    expect(await screen.findByText('Entre para ver suas finanças')).toBeInTheDocument()
  })

  it('permite tentar de novo quando a API está fora do ar', async () => {
    const api = mockApi({ ...loggedInRoutes(), 'GET /auth/me/': { status: 500 } })
    const { user } = renderApp('/')

    await user.click(await screen.findByRole('button', { name: 'Tentar novamente' }))
    expect(api.find('GET', '/auth/me/')).toHaveLength(2)

    api.set('GET /auth/me/', { data: USER })
    await user.click(screen.getByRole('button', { name: 'Tentar novamente' }))
    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Olá, Ana' })).toBeInTheDocument(),
    )
  })
})
