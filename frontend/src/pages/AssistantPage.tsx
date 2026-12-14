import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { api, parseApiError } from '../api/client'
import { useApiQuery } from '../api/hooks'
import { useAuth } from '../auth/context'
import { Empty, FormError, LoadError, Loading } from '../components/ui'

/** Quantas mensagens anteriores acompanham cada pergunta (limite da API). */
const HISTORY = 20

const SUGGESTIONS = [
  'Quanto gastei este mês, por categoria?',
  'Algum orçamento está perto do limite?',
  'O que ainda tenho a pagar este mês?',
  'Quanto falta para cada meta?',
]

interface Message {
  role: 'user' | 'assistant'
  content: string
  sources?: string[]
}

interface Reply {
  text: string
  sources: string[]
}

/** Só texto, começando por uma pergunta, como a API exige. */
function history(messages: Message[]) {
  const recent = messages.slice(-HISTORY)
  const start = recent.findIndex((m) => m.role === 'user')
  return recent.slice(start).map(({ role, content }) => ({ role, content }))
}

function Chat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [question, setQuestion] = useState('')

  const ask = useMutation({
    mutationFn: async (text: string) => {
      const sent = history([...messages, { role: 'user', content: text }])
      return (await api.post<Reply>('/assistant/chat/', { messages: sent })).data
    },
    // A pergunta só entra na conversa quando respondida; se falhar, fica no campo.
    onSuccess: (reply, text) => {
      setMessages((current) => [
        ...current,
        { role: 'user', content: text },
        { role: 'assistant', content: reply.text, sources: reply.sources },
      ])
      setQuestion('')
    },
  })

  const send = (text: string) => {
    if (text.trim() && !ask.isPending) ask.mutate(text.trim())
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    send(question)
  }

  const keyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      send(question)
    }
  }

  return (
    <>
      <ul className="chat" aria-label="Conversa" aria-live="polite">
        {messages.map((message, index) => (
          <li key={index} className={`message ${message.role}`}>
            <strong>{message.role === 'user' ? 'Você' : 'Assistente'}</strong>
            <p>{message.content}</p>
            {!!message.sources?.length && (
              <small className="muted">Consultou: {message.sources.join(', ')}</small>
            )}
          </li>
        ))}
      </ul>

      {!messages.length && !ask.isPending && (
        <div className="filters">
          {SUGGESTIONS.map((text) => (
            <button
              key={text}
              type="button"
              onClick={() => {
                setQuestion(text)
                send(text)
              }}
            >
              {text}
            </button>
          ))}
        </div>
      )}

      {ask.isPending && (
        <p className="muted" role="status">
          Consultando seus dados…
        </p>
      )}
      <FormError message={ask.error ? parseApiError(ask.error).message : undefined} />

      <form className="ask" onSubmit={submit}>
        <textarea
          aria-label="Sua pergunta"
          placeholder="Pergunte sobre suas finanças"
          rows={2}
          maxLength={2000}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={keyDown}
        />
        <button type="submit" className="primary" disabled={ask.isPending || !question.trim()}>
          Perguntar
        </button>
      </form>

      {!!messages.length && (
        <div>
          <button type="button" onClick={() => setMessages([])} disabled={ask.isPending}>
            Nova conversa
          </button>
        </div>
      )}
    </>
  )
}

export function AssistantPage() {
  const { user } = useAuth()
  const consentKey = `cobs-assistant-consent:gemini:${user?.id}`
  const [accepted, setAccepted] = useState(() => localStorage.getItem(consentKey) === 'yes')
  const status = useApiQuery<{ enabled: boolean }>('/assistant/')

  const accept = () => {
    localStorage.setItem(consentKey, 'yes')
    setAccepted(true)
  }

  return (
    <>
      <div className="page-header">
        <h1>Assistente</h1>
      </div>
      <p className="muted">
        Responde perguntas sobre seus dados. Só consulta: não cria nem altera nada. A conversa não é
        salva e as respostas podem conter erros, então confira os valores importantes.
      </p>

      {status.isPending ? (
        <Loading />
      ) : status.isError ? (
        <LoadError onRetry={() => status.refetch()} />
      ) : !status.data.enabled ? (
        <Empty>O assistente não está configurado neste servidor.</Empty>
      ) : !accepted ? (
        <section className="card">
          <h2>Seus dados saem do COBS</h2>
          <p>
            Para responder, suas perguntas e os dados consultados (nomes de contas e categorias,
            descrições, valores e datas) são enviados à API do Gemini, do Google. Descrições
            importadas de extratos podem conter nomes de outras pessoas. Seu nome e e-mail de
            cadastro não são enviados.
          </p>
          <div>
            <button type="button" className="primary" onClick={accept}>
              Entendi e quero usar
            </button>
          </div>
        </section>
      ) : (
        <Chat />
      )}
    </>
  )
}
