import { screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { mockApi } from './api'
import { loggedInRoutes } from './fixtures'
import { renderApp, USER } from './render'

const routes = (enabled = true) => ({
  ...loggedInRoutes(),
  'GET /assistant/': { data: { enabled } },
  'POST /assistant/chat/': {
    data: { text: 'Você gastou R$ 90,00.', sources: ['resumo do mês'] },
  },
})

const accept = () => localStorage.setItem(`cobs-assistant-consent:gemini:${USER.id}`, 'yes')

describe('Assistente', () => {
  beforeEach(() => localStorage.clear())

  it('só libera a conversa depois de avisar que os dados saem do app', async () => {
    const api = mockApi(routes())
    const { user } = renderApp('/assistente')

    await screen.findByText(/enviados à API do Gemini/)
    expect(screen.queryByLabelText('Sua pergunta')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Entendi e quero usar' }))

    expect(screen.getByLabelText('Sua pergunta')).toBeInTheDocument()
    expect(api.find('POST', '/assistant/chat/')).toHaveLength(0)
  })

  it('envia a pergunta com o histórico e mostra o que foi consultado', async () => {
    accept()
    const api = mockApi(routes())
    const { user } = renderApp('/assistente')

    const field = await screen.findByLabelText('Sua pergunta')
    await user.type(field, 'Quanto gastei?{Enter}')
    const conversation = screen.getByRole('list', { name: 'Conversa' })
    await within(conversation).findByText('Você gastou R$ 90,00.')
    expect(within(conversation).getByText('Consultou: resumo do mês')).toBeInTheDocument()
    expect(field).toHaveValue('')

    await user.type(field, 'E no mês passado?')
    await user.click(screen.getByRole('button', { name: 'Perguntar' }))
    await within(conversation).findByText('E no mês passado?')

    expect(api.find('POST', '/assistant/chat/').at(-1)?.data).toEqual({
      messages: [
        { role: 'user', content: 'Quanto gastei?' },
        { role: 'assistant', content: 'Você gastou R$ 90,00.' },
        { role: 'user', content: 'E no mês passado?' },
      ],
    })
  })

  it('mantém a pergunta no campo quando a resposta falha', async () => {
    accept()
    const api = mockApi(routes())
    api.set('POST /assistant/chat/', {
      status: 502,
      data: { detail: 'O assistente falhou. Tente novamente.' },
    })
    const { user } = renderApp('/assistente')

    const field = await screen.findByLabelText('Sua pergunta')
    await user.type(field, 'Quanto gastei?{Enter}')

    expect(await screen.findByRole('alert')).toHaveTextContent('O assistente falhou')
    expect(field).toHaveValue('Quanto gastei?')
    expect(
      within(screen.getByRole('list', { name: 'Conversa' })).queryAllByRole('listitem'),
    ).toHaveLength(0)
  })

  it('avisa quando o servidor não tem o assistente', async () => {
    accept()
    mockApi(routes(false))
    renderApp('/assistente')

    await screen.findByText('O assistente não está configurado neste servidor.')
    expect(screen.queryByLabelText('Sua pergunta')).not.toBeInTheDocument()
  })
})
