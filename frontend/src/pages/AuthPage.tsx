import { Link } from 'react-router-dom'
import { z } from 'zod'
import { useAuth } from '../auth/context'
import { Field, FormError } from '../components/ui'
import { useApiForm } from '../components/useApiForm'

const email = z.email('Informe um e-mail válido.')
const login = z.object({
  email,
  password: z.string().min(1, 'Informe a senha.'),
  first_name: z.string(),
})
const register = login.extend({
  password: z.string().min(8, 'Use pelo menos 8 caracteres.'),
})

export function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const { signIn } = useAuth()
  const isRegister = mode === 'register'
  const form = useApiForm(isRegister ? register : login, {
    email: '',
    password: '',
    first_name: '',
  })
  const { errors, isSubmitting } = form.formState

  return (
    <main className="auth">
      <form className="card" onSubmit={form.submit((v) => signIn(mode, v))} noValidate>
        <h1>COBS</h1>
        <p className="muted">
          {isRegister ? 'Crie sua conta' : 'Entre para ver suas finanças'}
        </p>
        {isRegister && (
          <Field label="Nome" error={errors.first_name?.message}>
            <input autoComplete="given-name" {...form.register('first_name')} />
          </Field>
        )}
        <Field label="E-mail" error={errors.email?.message}>
          <input type="email" autoComplete="email" {...form.register('email')} />
        </Field>
        <Field label="Senha" error={errors.password?.message}>
          <input
            type="password"
            autoComplete={isRegister ? 'new-password' : 'current-password'}
            {...form.register('password')}
          />
        </Field>
        <FormError message={form.formError} />
        <button className="primary" disabled={isSubmitting}>
          {isRegister ? 'Criar conta' : 'Entrar'}
        </button>
        <p className="muted">
          {isRegister ? (
            <Link to="/entrar">Já tenho conta</Link>
          ) : (
            <Link to="/cadastro">Criar uma conta</Link>
          )}
        </p>
      </form>
    </main>
  )
}
