import { useWatch } from 'react-hook-form'
import { z } from 'zod'
import { useAccounts, useCategories, useChange } from '../api/hooks'
import { STATUSES, TRANSACTION_TYPES, type Transaction } from '../api/types'
import { dateInput, money } from '../lib/format'
import { Field, FormError, Loading } from './ui'
import { useApiForm } from './useApiForm'

const schema = z
  .object({
    type: z.enum(['expense', 'income', 'transfer', 'refund']),
    description: z.string().trim().min(1, 'Informe a descrição.').max(200),
    amount: z
      .string()
      .regex(/^\d{1,12}(\.\d{1,2})?$/, 'Informe um valor válido.')
      .refine((v) => Number(v) > 0, 'O valor deve ser maior que zero.'),
    transaction_date: z.string().min(1, 'Informe a data.'),
    account: z.string().min(1, 'Selecione a conta.'),
    destination_account: z.string(),
    category: z.string(),
    status: z.enum(['paid', 'pending', 'cancelled']),
  })
  .refine((v) => v.type !== 'transfer' || v.destination_account !== '', {
    path: ['destination_account'],
    message: 'Selecione a conta de destino.',
  })

// Situações oferecidas a partir da atual (as mesmas regras do backend).
const NEXT_STATUSES: Record<Transaction['status'], Transaction['status'][]> = {
  pending: ['pending', 'paid', 'cancelled'],
  paid: ['paid', 'pending'],
  cancelled: ['cancelled', 'pending'],
}

export function TransactionForm({
  transaction,
  onDone,
}: {
  transaction?: Transaction
  onDone: () => void
}) {
  const accounts = useAccounts()
  const categories = useCategories()
  const change = useChange(onDone)
  const originalDate = transaction
    ? dateInput(new Date(transaction.transaction_date))
    : undefined
  const form = useApiForm(schema, {
    type: transaction?.type ?? 'expense',
    description: transaction?.description ?? '',
    amount: transaction?.amount ?? '',
    transaction_date: originalDate ?? dateInput(new Date()),
    account: String(transaction?.account ?? ''),
    destination_account: String(transaction?.destination_account ?? ''),
    category: String(transaction?.category ?? ''),
    status: transaction?.status ?? 'paid',
  })
  const { errors, isSubmitting } = form.formState
  const type = useWatch({ control: form.control, name: 'type' })
  // Valor e tipo de uma parcela são definidos pela compra parcelada.
  const isInstallment = !!transaction?.installment_purchase
  // Tipo e categoria de um estorno vêm da despesa original.
  const isRefund = transaction?.type === 'refund'
  const statusOptions = transaction
    ? NEXT_STATUSES[transaction.status]
    : (['paid', 'pending'] as const)

  if (accounts.isPending || categories.isPending) return <Loading />

  // Registros inativos só aparecem se a movimentação já os utiliza.
  const accountOptions = (current?: number | null) =>
    (accounts.data ?? [])
      .filter((a) => a.is_active || a.id === current)
      .map((a) => (
        <option key={a.id} value={a.id}>
          {a.name}
        </option>
      ))

  const submit = form.submit((values) => {
    const isTransfer = values.type === 'transfer'
    const data = {
      ...values,
      account: Number(values.account),
      destination_account: isTransfer ? Number(values.destination_account) : null,
      category: isTransfer || !values.category ? null : Number(values.category),
      transaction_date:
        values.transaction_date === originalDate
          ? transaction!.transaction_date
          : new Date(`${values.transaction_date}T12:00:00`).toISOString(),
    }
    return change.mutateAsync(
      transaction
        ? { method: 'patch', url: `/transactions/${transaction.id}/`, data }
        : { method: 'post', url: '/transactions/', data },
    )
  })

  return (
    <form noValidate onSubmit={submit}>
      {isRefund ? (
        <p className="muted">
          Estorno de “{transaction.refund_of_description}”. O valor volta para a conta
          na data informada e reduz as despesas desse mês.
        </p>
      ) : isInstallment ? (
        <p className="muted">
          Parcela {transaction.installment_number}/{transaction.installment_count} ·{' '}
          {money(transaction.amount)}. Valor e tipo são definidos pela compra parcelada.
        </p>
      ) : (
        <Field label="Tipo" error={errors.type?.message}>
          <select
            {...form.register('type', {
              onChange: () => form.setValue('category', ''),
            })}
          >
            {Object.entries(TRANSACTION_TYPES).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
      )}
      <Field label="Descrição" error={errors.description?.message}>
        <input {...form.register('description')} />
      </Field>
      {!isInstallment && (
        <Field label="Valor (R$)" error={errors.amount?.message}>
          <input type="number" step="0.01" min="0.01" {...form.register('amount')} />
        </Field>
      )}
      <Field label="Data" error={errors.transaction_date?.message}>
        <input type="date" {...form.register('transaction_date')} />
      </Field>
      <Field
        label={type === 'transfer' ? 'Conta de origem' : 'Conta'}
        error={errors.account?.message}
      >
        <select {...form.register('account')}>
          <option value="">Selecione…</option>
          {accountOptions(transaction?.account)}
        </select>
      </Field>
      {type === 'transfer' ? (
        <Field label="Conta de destino" error={errors.destination_account?.message}>
          <select {...form.register('destination_account')}>
            <option value="">Selecione…</option>
            {accountOptions(transaction?.destination_account)}
          </select>
        </Field>
      ) : isRefund ? null : (
        <Field label="Categoria" error={errors.category?.message}>
          <select {...form.register('category')}>
            <option value="">Sem categoria</option>
            {(categories.data ?? [])
              .filter(
                (c) =>
                  c.type === type && (c.is_active || c.id === transaction?.category),
              )
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
          </select>
        </Field>
      )}
      <Field label="Situação" error={errors.status?.message}>
        <select {...form.register('status')}>
          {statusOptions.map((value) => (
            <option key={value} value={value}>
              {STATUSES[value]}
            </option>
          ))}
        </select>
      </Field>
      <FormError message={form.formError} />
      <button className="primary" disabled={isSubmitting}>
        Salvar
      </button>
    </form>
  )
}
