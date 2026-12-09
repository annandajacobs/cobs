import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { z } from 'zod'
import { api } from '../api/client'
import type { User } from '../api/types'
import { useAuth } from '../auth/context'
import { Field, FormError } from '../components/ui'
import { useApiForm } from '../components/useApiForm'

const profile = z.object({
  first_name: z.string().max(150),
  last_name: z.string().max(150),
  email: z.email('Informe um e-mail válido.'),
})

const password = z.object({
  current_password: z.string().min(1, 'Informe a senha atual.'),
  new_password: z.string().min(8, 'Use pelo menos 8 caracteres.'),
})

export function ProfilePage() {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [notice, setNotice] = useState('')
  const info = useApiForm(profile, {
    first_name: user?.first_name ?? '',
    last_name: user?.last_name ?? '',
    email: user?.email ?? '',
  })
  const secret = useApiForm(password, { current_password: '', new_password: '' })

  return (
    <>
      <header className="page-header">
        <h1>Perfil</h1>
      </header>
      <p role="status">{notice}</p>
      <div className="grid">
        <form
          className="card"
          noValidate
          onSubmit={info.submit(async (values) => {
            setNotice('')
            const { data } = await api.patch<User>('/auth/me/', values)
            queryClient.setQueryData(['me'], data)
            setNotice('Dados atualizados.')
          })}
        >
          <h2>Seus dados</h2>
          <Field label="Nome" error={info.formState.errors.first_name?.message}>
            <input {...info.register('first_name')} />
          </Field>
          <Field label="Sobrenome" error={info.formState.errors.last_name?.message}>
            <input {...info.register('last_name')} />
          </Field>
          <Field label="E-mail" error={info.formState.errors.email?.message}>
            <input type="email" {...info.register('email')} />
          </Field>
          <FormError message={info.formError} />
          <button className="primary" disabled={info.formState.isSubmitting}>
            Salvar
          </button>
        </form>

        <form
          className="card"
          noValidate
          onSubmit={secret.submit(async (values) => {
            setNotice('')
            await api.post('/auth/password/', values)
            secret.reset()
            setNotice('Senha alterada.')
          })}
        >
          <h2>Alterar senha</h2>
          <Field
            label="Senha atual"
            error={secret.formState.errors.current_password?.message}
          >
            <input
              type="password"
              autoComplete="current-password"
              {...secret.register('current_password')}
            />
          </Field>
          <Field label="Nova senha" error={secret.formState.errors.new_password?.message}>
            <input
              type="password"
              autoComplete="new-password"
              {...secret.register('new_password')}
            />
          </Field>
          <FormError message={secret.formError} />
          <button className="primary" disabled={secret.formState.isSubmitting}>
            Alterar senha
          </button>
        </form>
      </div>
    </>
  )
}
