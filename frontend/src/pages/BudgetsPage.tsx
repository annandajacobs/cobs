import { useState } from 'react'
import { z } from 'zod'
import { parseApiError } from '../api/client'
import { useApiQuery, useCategories, useChange } from '../api/hooks'
import type { Budget } from '../api/types'
import { LevelBadge, Meter } from '../components/progress'
import { Empty, Field, FormError, Loading, LoadError, Modal } from '../components/ui'
import { useApiForm } from '../components/useApiForm'
import { currentMonth, money, MONEY_PATTERN } from '../lib/format'

const schema = z.object({
  category: z.string(),
  amount: z
    .string()
    .regex(MONEY_PATTERN, 'Informe um valor válido.')
    .refine((v) => Number(v) > 0, 'O limite deve ser maior que zero.'),
})

function BudgetForm({
  month,
  budget,
  onDone,
}: {
  month: string
  budget?: Budget
  onDone: () => void
}) {
  const categories = useCategories()
  const change = useChange(onDone)
  const form = useApiForm(schema, {
    category: String(budget?.category ?? ''),
    amount: budget?.amount ?? '',
  })
  const { errors, isSubmitting } = form.formState

  return (
    <form
      noValidate
      onSubmit={form.submit(({ category, amount }) =>
        change.mutateAsync(
          budget
            ? { method: 'patch', url: `/budgets/${budget.id}/`, data: { amount } }
            : {
                method: 'post',
                url: '/budgets/',
                data: { month, amount, category: category ? Number(category) : null },
              },
        ),
      )}
    >
      {budget ? (
        <p className="muted">{budget.category_name ?? 'Geral (todas as despesas)'}</p>
      ) : (
        <Field label="Categoria" error={errors.category?.message}>
          <select {...form.register('category')}>
            <option value="">Geral (todas as despesas)</option>
            {(categories.data ?? [])
              .filter((c) => c.type === 'expense' && c.is_active)
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
          </select>
        </Field>
      )}
      <Field label="Limite do mês (R$)" error={errors.amount?.message}>
        <input type="number" step="0.01" min="0.01" {...form.register('amount')} />
      </Field>
      <FormError message={form.formError} />
      <button className="primary" disabled={isSubmitting}>
        Salvar
      </button>
    </form>
  )
}

function BudgetCard({
  budget,
  onEdit,
  onDelete,
}: {
  budget: Budget
  onEdit: () => void
  onDelete: () => void
}) {
  const name = budget.category_name ?? 'Geral'
  const committed = Number(budget.committed) > 0
  return (
    <li className="card">
      <div className="row">
        <h2>{name}</h2>
        <LevelBadge level={budget.level} />
      </div>
      <Meter label={`Consumo de ${name}`} value={budget.percentage} level={budget.level} />
      <p>
        {money(budget.spent)} de {money(budget.amount)} ·{' '}
        {budget.percentage.toLocaleString('pt-BR')}%
      </p>
      <p className={Number(budget.available) < 0 ? 'error' : 'muted'}>
        {Number(budget.available) < 0
          ? `Ultrapassado em ${money(-Number(budget.available))}`
          : `Disponível: ${money(budget.available)}`}
      </p>
      {committed && (
        <p className="muted">
          Pendentes: {money(budget.committed)} · previsão de{' '}
          {budget.projected_percentage.toLocaleString('pt-BR')}%
          {budget.projected_level !== 'ok' && budget.level === 'ok' && ' (atenção)'}
        </p>
      )}
      <div className="actions">
        <button type="button" onClick={onEdit}>
          Editar
        </button>
        <button type="button" className="danger" onClick={onDelete}>
          Excluir
        </button>
      </div>
    </li>
  )
}

export function BudgetsPage() {
  const [selected, setSelected] = useState(currentMonth)
  const month = selected || currentMonth()
  const budgets = useApiQuery<Budget[]>('/budgets/', { month })
  const change = useChange()
  const [editing, setEditing] = useState<Budget | 'new' | null>(null)
  const close = () => setEditing(null)

  return (
    <>
      <header className="page-header">
        <h1>Orçamentos</h1>
        <div className="actions">
          <input
            type="month"
            aria-label="Mês do orçamento"
            value={month}
            onChange={(e) => setSelected(e.target.value)}
          />
          <button
            type="button"
            onClick={() =>
              change.mutate({ method: 'post', url: '/budgets/copy/', data: { month } })
            }
          >
            Copiar do mês anterior
          </button>
          <button type="button" className="primary" onClick={() => setEditing('new')}>
            Novo orçamento
          </button>
        </div>
      </header>
      <p className="muted">
        O gasto considera despesas realizadas no mês. Pendentes aparecem como previsão;
        canceladas e estornadas não contam.
      </p>
      <FormError message={change.error ? parseApiError(change.error).message : ''} />

      {budgets.isPending ? (
        <Loading />
      ) : budgets.isError ? (
        <LoadError onRetry={() => budgets.refetch()} />
      ) : !budgets.data.length ? (
        <Empty>Nenhum orçamento definido para este mês.</Empty>
      ) : (
        <ul className="grid">
          {budgets.data.map((budget) => (
            <BudgetCard
              key={budget.id}
              budget={budget}
              onEdit={() => setEditing(budget)}
              onDelete={() => {
                const name = budget.category_name ?? 'Geral'
                if (window.confirm(`Excluir o orçamento "${name}"?`)) {
                  change.mutate({ method: 'delete', url: `/budgets/${budget.id}/` })
                }
              }}
            />
          ))}
        </ul>
      )}

      {editing && (
        <Modal
          title={editing === 'new' ? 'Novo orçamento' : 'Editar orçamento'}
          onClose={close}
        >
          <BudgetForm
            month={month}
            budget={editing === 'new' ? undefined : editing}
            onDone={close}
          />
        </Modal>
      )}
    </>
  )
}
