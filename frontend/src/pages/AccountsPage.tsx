import { useState } from 'react'
import { useWatch } from 'react-hook-form'
import { Link } from 'react-router-dom'
import { z } from 'zod'
import { parseApiError } from '../api/client'
import { useAccounts, useChange } from '../api/hooks'
import { ACCOUNT_TYPES, type Account } from '../api/types'
import { Empty, Field, FormError, Loading, LoadError, Modal } from '../components/ui'
import { useApiForm } from '../components/useApiForm'
import { Meter } from '../components/progress'
import { money, MONEY_PATTERN } from '../lib/format'

const day = (message: string) =>
  z.string().refine((v) => v === '' || (/^\d+$/.test(v) && +v >= 1 && +v <= 28), message)

const schema = z
  .object({
    name: z.string().trim().min(1, 'Informe o nome.').max(100),
    type: z.enum(['checking', 'savings', 'cash', 'digital', 'credit_card']),
    institution: z.string().max(100),
    initial_balance: z.string().regex(/^-?\d{1,12}(\.\d{1,2})?$/, 'Informe um valor válido.'),
    credit_limit: z.string(),
    closing_day: day('Use um dia de 1 a 28.'),
    due_day: day('Use um dia de 1 a 28.'),
    is_active: z.boolean(),
  })
  .superRefine((v, ctx) => {
    if (v.type !== 'credit_card') return
    if (!MONEY_PATTERN.test(v.credit_limit) || Number(v.credit_limit) <= 0) {
      ctx.addIssue({
        code: 'custom',
        path: ['credit_limit'],
        message: 'Informe o limite.',
      })
    }
    for (const field of ['closing_day', 'due_day'] as const) {
      if (!v[field]) {
        ctx.addIssue({
          code: 'custom',
          path: [field],
          message: 'Informe o dia (1 a 28).',
        })
      }
    }
  })

function AccountForm({ account, onDone }: { account?: Account; onDone: () => void }) {
  const change = useChange(onDone)
  const form = useApiForm(schema, {
    name: account?.name ?? '',
    type: account?.type ?? 'checking',
    institution: account?.institution ?? '',
    initial_balance: account?.initial_balance ?? '0.00',
    credit_limit: account?.credit_limit ?? '',
    closing_day: account?.closing_day ? String(account.closing_day) : '',
    due_day: account?.due_day ? String(account.due_day) : '',
    is_active: account?.is_active ?? true,
  })
  const { errors, isSubmitting } = form.formState
  const isCard = useWatch({ control: form.control, name: 'type' }) === 'credit_card'

  return (
    <form
      noValidate
      onSubmit={form.submit(({ credit_limit, closing_day, due_day, ...values }) => {
        // Só cartões têm limite e dias; as demais contas não enviam esses campos.
        const data =
          values.type === 'credit_card'
            ? {
                ...values,
                credit_limit,
                closing_day: Number(closing_day),
                due_day: Number(due_day),
              }
            : {
                ...values,
                credit_limit: null,
                closing_day: null,
                due_day: null,
              }
        return change.mutateAsync(
          account
            ? { method: 'patch', url: `/accounts/${account.id}/`, data }
            : { method: 'post', url: '/accounts/', data },
        )
      })}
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
      {isCard ? (
        <>
          <Field label="Limite (R$)" error={errors.credit_limit?.message}>
            <input type="number" step="0.01" min="0.01" {...form.register('credit_limit')} />
          </Field>
          <Field label="Dia de fechamento" error={errors.closing_day?.message}>
            <input type="number" min="1" max="28" {...form.register('closing_day')} />
          </Field>
          <Field label="Dia de vencimento" error={errors.due_day?.message}>
            <input type="number" min="1" max="28" {...form.register('due_day')} />
          </Field>
          <p className="muted">
            Compras até o dia do fechamento entram na fatura do mês; as seguintes, na fatura do mês
            seguinte. Mudar o dia vale só para novas compras.
          </p>
        </>
      ) : (
        <Field label="Saldo inicial (R$)" error={errors.initial_balance?.message}>
          <input type="number" step="0.01" {...form.register('initial_balance')} />
        </Field>
      )}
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

/** Limite do cartão: o total das compras (parcelas futuras incluídas) o consome. */
function CardSummary({ account }: { account: Account }) {
  const limit = Number(account.credit_limit)
  const used = Number(account.used_limit)
  const percent = limit > 0 ? Math.round((used / limit) * 100) : 0
  return (
    <>
      <p className="figure">{money(account.available_limit ?? 0)}</p>
      <p className="muted">Limite disponível de {money(limit)}</p>
      <Meter
        label={`Limite usado de ${account.name}`}
        value={percent}
        level={percent > 100 ? 'exceeded' : percent >= 80 ? 'warning' : 'ok'}
      />
      <p className="muted">
        Em uso: {money(used)} · Fecha dia {account.closing_day} · Vence dia {account.due_day}
      </p>
      <p>
        <Link to={`/contas/${account.id}/faturas`}>Ver faturas</Link>
      </p>
    </>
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
              {account.type === 'credit_card' ? (
                <CardSummary account={account} />
              ) : (
                <>
                  <p className="figure">{money(account.current_balance)}</p>
                  <p className="muted">Previsto: {money(account.projected_balance)}</p>
                </>
              )}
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
                      remove.mutate({
                        method: 'delete',
                        url: `/accounts/${account.id}/`,
                      })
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
