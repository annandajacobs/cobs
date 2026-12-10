import { useState } from 'react'
import { z } from 'zod'
import { parseApiError } from '../api/client'
import { useAccounts, useChange } from '../api/hooks'
import { ACCOUNT_TYPES, type Account } from '../api/types'
import { Empty, Field, FormError, Loading, LoadError, Modal } from '../components/ui'
import { useApiForm } from '../components/useApiForm'
import { money } from '../lib/format'

const schema = z.object({
  name: z.string().trim().min(1, 'Informe o nome.').max(100),
  type: z.enum(['checking', 'savings', 'cash', 'digital']),
  institution: z.string().max(100),
  initial_balance: z
    .string()
    .regex(/^-?\d{1,12}(\.\d{1,2})?$/, 'Informe um valor válido.'),
  is_active: z.boolean(),
})

function AccountForm({ account, onDone }: { account?: Account; onDone: () => void }) {
  const change = useChange(onDone)
  const form = useApiForm(schema, {
    name: account?.name ?? '',
    type: account?.type ?? 'checking',
    institution: account?.institution ?? '',
    initial_balance: account?.initial_balance ?? '0.00',
    is_active: account?.is_active ?? true,
  })
  const { errors, isSubmitting } = form.formState

  return (
    <form
      noValidate
      onSubmit={form.submit((data) =>
        change.mutateAsync(
          account
            ? { method: 'patch', url: `/accounts/${account.id}/`, data }
            : { method: 'post', url: '/accounts/', data },
        ),
      )}
    >
      <Field label="Nome" error={errors.name?.message}>
        <input {...form.register('name')} />
      </Field>
      <Field label="Tipo" error={errors.type?.message}>
        <select {...form.register('type')}>
          {Object.entries(ACCOUNT_TYPES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Instituição (opcional)" error={errors.institution?.message}>
        <input {...form.register('institution')} />
      </Field>
      <Field label="Saldo inicial (R$)" error={errors.initial_balance?.message}>
        <input type="number" step="0.01" {...form.register('initial_balance')} />
      </Field>
      <label className="check">
        <input type="checkbox" {...form.register('is_active')} /> Conta ativa
      </label>
      <FormError message={form.formError} />
      <button className="primary" disabled={isSubmitting}>
        Salvar
      </button>
    </form>
  )
}

export function AccountsPage() {
  const accounts = useAccounts()
  const remove = useChange()
  const [editing, setEditing] = useState<Account | 'new' | null>(null)
  const close = () => setEditing(null)

  return (
    <>
      <header className="page-header">
        <h1>Contas</h1>
        <button type="button" className="primary" onClick={() => setEditing('new')}>
          Nova conta
        </button>
      </header>
      <FormError message={remove.error ? parseApiError(remove.error).message : ''} />

      {accounts.isPending ? (
        <Loading />
      ) : accounts.isError ? (
        <LoadError onRetry={() => accounts.refetch()} />
      ) : !accounts.data.length ? (
        <Empty>Cadastre sua primeira conta para começar.</Empty>
      ) : (
        <ul className="grid">
          {accounts.data.map((account) => (
            <li key={account.id} className={account.is_active ? 'card' : 'card inactive'}>
              <h2>{account.name}</h2>
              <p className="muted">
                {ACCOUNT_TYPES[account.type]}
                {account.institution && ` · ${account.institution}`}
                {!account.is_active && ' · Inativa'}
              </p>
              <p className="figure">{money(account.current_balance)}</p>
              <p className="muted">Previsto: {money(account.projected_balance)}</p>
              {Number(account.reserved_balance) > 0 && (
                <p className={Number(account.available_balance) < 0 ? 'error' : 'muted'}>
                  Reservado para metas: {money(account.reserved_balance)} · Livre:{' '}
                  {money(account.available_balance)}
                </p>
              )}
              <div className="actions">
                <button type="button" onClick={() => setEditing(account)}>
                  Editar
                </button>
                <button
                  type="button"
                  className="danger"
                  onClick={() => {
                    if (window.confirm(`Excluir a conta "${account.name}"?`)) {
                      remove.mutate({ method: 'delete', url: `/accounts/${account.id}/` })
                    }
                  }}
                >
                  Excluir
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {editing && (
        <Modal title={editing === 'new' ? 'Nova conta' : 'Editar conta'} onClose={close}>
          <AccountForm account={editing === 'new' ? undefined : editing} onDone={close} />
        </Modal>
      )}
    </>
  )
}
