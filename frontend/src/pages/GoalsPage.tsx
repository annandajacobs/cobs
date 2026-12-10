import { TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { z } from 'zod'
import { parseApiError } from '../api/client'
import { useAccounts, useApiQuery, useChange } from '../api/hooks'
import { GOAL_STATUSES, type Contribution, type Goal, type Page } from '../api/types'
import { Meter } from '../components/progress'
import { Empty, Field, FormError, Loading, LoadError, Modal } from '../components/ui'
import { useApiForm } from '../components/useApiForm'
import { dateInput, money, MONEY_PATTERN, plainDate } from '../lib/format'

const amount = z
  .string()
  .regex(MONEY_PATTERN, 'Informe um valor válido.')
  .refine((v) => Number(v) > 0, 'O valor deve ser maior que zero.')

const goalSchema = z.object({
  name: z.string().trim().min(1, 'Informe o nome.').max(100),
  account: z.string().min(1, 'Selecione a conta onde o dinheiro fica guardado.'),
  target_amount: amount,
  target_date: z.string(),
})

function GoalForm({ goal, onDone }: { goal?: Goal; onDone: () => void }) {
  const change = useChange(onDone)
  const accounts = useAccounts()
  const form = useApiForm(goalSchema, {
    name: goal?.name ?? '',
    account: String(goal?.account ?? ''),
    target_amount: goal?.target_amount ?? '',
    target_date: goal?.target_date ?? '',
  })
  const { errors, isSubmitting } = form.formState

  return (
    <form
      noValidate
      onSubmit={form.submit((values) => {
        const data = {
          ...values,
          account: Number(values.account),
          target_date: values.target_date || null,
        }
        return change.mutateAsync(
          goal
            ? { method: 'patch', url: `/goals/${goal.id}/`, data }
            : { method: 'post', url: '/goals/', data },
        )
      })}
    >
      <Field label="Nome" error={errors.name?.message}>
        <input {...form.register('name')} />
      </Field>
      <Field label="Conta onde o dinheiro fica guardado" error={errors.account?.message}>
        <select {...form.register('account')}>
          <option value="">Selecione…</option>
          {(accounts.data ?? [])
            .filter((a) => a.is_active || a.id === goal?.account)
            .map((a) => (
              <option key={a.id} value={a.id}>
                {a.name} (livre: {money(a.available_balance)})
              </option>
            ))}
        </select>
      </Field>
      <Field label="Valor desejado (R$)" error={errors.target_amount?.message}>
        <input type="number" step="0.01" min="0.01" {...form.register('target_amount')} />
      </Field>
      <Field label="Data prevista (opcional)" error={errors.target_date?.message}>
        <input type="date" {...form.register('target_date')} />
      </Field>
      <FormError message={form.formError} />
      <button className="primary" disabled={isSubmitting}>
        Salvar
      </button>
    </form>
  )
}

const contributionSchema = z.object({
  kind: z.enum(['deposit', 'withdrawal']),
  amount,
  date: z.string().min(1, 'Informe a data.'),
  note: z.string().max(200),
})

function Contributions({ goal }: { goal: Goal }) {
  const url = `/goals/${goal.id}/contributions/`
  const history = useApiQuery<Page<Contribution>>(url, { page_size: 100 })
  const change = useChange()
  const form = useApiForm(contributionSchema, {
    kind: 'deposit',
    amount: '',
    date: dateInput(new Date()),
    note: '',
  })
  const { errors, isSubmitting } = form.formState

  return (
    <>
      <p className="muted">
        Aportes reservam parte do saldo de {goal.account_name ?? 'uma conta'}: o
        dinheiro continua lá e o patrimônio não muda, mas o valor deixa de aparecer
        como livre. Só é possível reservar o saldo livre da conta.
      </p>
      {goal.status === 'cancelled' ? (
        <p className="muted">Metas canceladas não recebem aportes.</p>
      ) : !goal.account ? (
        <p className="error">Edite a meta e escolha a conta onde o dinheiro fica guardado.</p>
      ) : (
        <form
          noValidate
          onSubmit={form.submit(async ({ kind, amount, date, note }) => {
            const value = kind === 'withdrawal' ? `-${amount}` : amount
            await change.mutateAsync({
              method: 'post',
              url,
              data: { amount: value, date, note },
            })
            form.reset({ kind, amount: '', date, note: '' })
          })}
        >
          <Field label="Operação" error={errors.kind?.message}>
            <select {...form.register('kind')}>
              <option value="deposit">Aporte</option>
              <option value="withdrawal">Resgate</option>
            </select>
          </Field>
          <Field label="Valor (R$)" error={errors.amount?.message}>
            <input type="number" step="0.01" min="0.01" {...form.register('amount')} />
          </Field>
          <Field label="Data" error={errors.date?.message}>
            <input type="date" {...form.register('date')} />
          </Field>
          <Field label="Observação (opcional)" error={errors.note?.message}>
            <input {...form.register('note')} />
          </Field>
          <FormError message={form.formError} />
          <button className="primary" disabled={isSubmitting}>
            Registrar
          </button>
        </form>
      )}

      <h3>Histórico</h3>
      <FormError message={change.error ? parseApiError(change.error).message : ''} />
      {history.isPending ? (
        <Loading />
      ) : history.isError ? (
        <LoadError onRetry={() => history.refetch()} />
      ) : !history.data.results.length ? (
        <Empty>Nenhum aporte registrado.</Empty>
      ) : (
        <ul className="rows" aria-label="Histórico de aportes">
          {history.data.results.map((c) => (
            <li key={c.id}>
              <span>{plainDate(c.date)}</span>
              <span className="grow">
                {Number(c.amount) < 0 ? 'Resgate' : 'Aporte'}
                {c.note && ` · ${c.note}`}
                {c.transaction_description && ` · ${c.transaction_description}`}
              </span>
              <span className={`number ${Number(c.amount) < 0 ? 'expense' : 'income'}`}>
                {money(c.amount)}
              </span>
              <button
                type="button"
                className="danger"
                aria-label={`Excluir ${Number(c.amount) < 0 ? 'resgate' : 'aporte'} de ${money(Math.abs(Number(c.amount)))}`}
                onClick={() => change.mutate({ method: 'delete', url: `${url}${c.id}/` })}
              >
                Excluir
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

function GoalCard({
  goal,
  onEdit,
  onContributions,
}: {
  goal: Goal
  onEdit: () => void
  onContributions: () => void
}) {
  const change = useChange()
  const cancelled = goal.status === 'cancelled'

  return (
    <li className={cancelled ? 'card inactive' : 'card'}>
      <div className="row">
        <h2>{goal.name}</h2>
        <span className="muted">{GOAL_STATUSES[goal.status]}</span>
      </div>
      {goal.account_name && <p className="muted">Guardado em {goal.account_name}</p>}
      <Meter label={`Progresso de ${goal.name}`} value={goal.progress} />
      <p>
        {money(goal.accumulated)} de {money(goal.target_amount)} ·{' '}
        {goal.progress.toLocaleString('pt-BR')}%
      </p>
      {goal.status === 'active' && <p className="muted">Faltam {money(goal.remaining)}</p>}
      {goal.account_shortfall && (
        <p className="level exceeded" role="alert">
          <TriangleAlert size={16} aria-hidden="true" />
          Reserva descoberta: o saldo de {goal.account_name} está{' '}
          {money(goal.account_shortfall)} abaixo do reservado para metas.
        </p>
      )}
      {goal.target_date && (
        <p className={goal.is_overdue ? 'error' : 'muted'}>
          {goal.is_overdue ? 'Prazo vencido em ' : 'Data prevista: '}
          {plainDate(goal.target_date)}
        </p>
      )}
      {goal.monthly_needed && (
        <p className="muted">Guarde {money(goal.monthly_needed)} por mês para chegar lá.</p>
      )}
      <FormError message={change.error ? parseApiError(change.error).message : ''} />
      <div className="actions">
        <button type="button" onClick={onContributions}>
          Aportes
        </button>
        <button type="button" onClick={onEdit}>
          Editar
        </button>
        <button
          type="button"
          onClick={() =>
            change.mutate({
              method: 'patch',
              url: `/goals/${goal.id}/`,
              data: { status: cancelled ? 'active' : 'cancelled' },
            })
          }
        >
          {cancelled ? 'Reativar' : 'Cancelar'}
        </button>
        <button
          type="button"
          className="danger"
          onClick={() => {
            if (window.confirm(`Excluir a meta "${goal.name}" e seu histórico?`)) {
              change.mutate({ method: 'delete', url: `/goals/${goal.id}/` })
            }
          }}
        >
          Excluir
        </button>
      </div>
    </li>
  )
}

export function GoalsPage() {
  const goals = useApiQuery<Goal[]>('/goals/')
  const [editing, setEditing] = useState<Goal | 'new' | null>(null)
  const [viewing, setViewing] = useState<number | null>(null)
  const close = () => setEditing(null)
  // Busca a meta atualizada para o modal refletir os aportes recém-registrados.
  const current = goals.data?.find((g) => g.id === viewing)

  return (
    <>
      <header className="page-header">
        <h1>Metas</h1>
        <button type="button" className="primary" onClick={() => setEditing('new')}>
          Nova meta
        </button>
      </header>

      {goals.isPending ? (
        <Loading />
      ) : goals.isError ? (
        <LoadError onRetry={() => goals.refetch()} />
      ) : !goals.data.length ? (
        <Empty>Crie sua primeira meta financeira.</Empty>
      ) : (
        <ul className="grid">
          {goals.data.map((goal) => (
            <GoalCard
              key={goal.id}
              goal={goal}
              onEdit={() => setEditing(goal)}
              onContributions={() => setViewing(goal.id)}
            />
          ))}
        </ul>
      )}

      {editing && (
        <Modal title={editing === 'new' ? 'Nova meta' : 'Editar meta'} onClose={close}>
          <GoalForm goal={editing === 'new' ? undefined : editing} onDone={close} />
        </Modal>
      )}
      {current && (
        <Modal title={`Aportes: ${current.name}`} onClose={() => setViewing(null)} wide>
          <p>
            {money(current.accumulated)} de {money(current.target_amount)} ·{' '}
            {current.progress.toLocaleString('pt-BR')}%
          </p>
          <Contributions goal={current} />
        </Modal>
      )}
    </>
  )
}
