import { z } from 'zod'
import { useAccounts, useChange } from '../api/hooks'
import type { Transaction } from '../api/types'
import { dateInput, money, MONEY_PATTERN } from '../lib/format'
import { Field, FormError, Loading } from './ui'
import { useApiForm } from './useApiForm'

/** Registra a devolução (total ou parcial) de uma despesa realizada. */
export function RefundForm({
  transaction,
  onDone,
}: {
  transaction: Transaction
  onDone: () => void
}) {
  const accounts = useAccounts()
  const change = useChange(onDone)
  const remaining =
    Math.round((Number(transaction.amount) - Number(transaction.refunded_amount ?? 0)) * 100) /
    100
  const schema = z.object({
    amount: z
      .string()
      .regex(MONEY_PATTERN, 'Informe um valor válido.')
      .refine((v) => Number(v) > 0, 'O valor deve ser maior que zero.')
      .refine((v) => Number(v) <= remaining, `O máximo é ${money(remaining)}.`),
    transaction_date: z.string().min(1, 'Informe a data.'),
    account: z.string().min(1, 'Selecione a conta.'),
    status: z.enum(['paid', 'pending']),
  })
  const form = useApiForm(schema, {
    amount: remaining.toFixed(2),
    transaction_date: dateInput(new Date()),
    account: String(transaction.account),
    status: 'paid',
  })
  const { errors, isSubmitting } = form.formState

  if (accounts.isPending) return <Loading />

  return (
    <form
      noValidate
      onSubmit={form.submit((values) =>
        change.mutateAsync({
          method: 'post',
          url: `/transactions/${transaction.id}/refund/`,
          data: {
            ...values,
            account: Number(values.account),
            transaction_date: new Date(`${values.transaction_date}T12:00:00`).toISOString(),
          },
        }),
      )}
    >
      <p className="muted">
        “{transaction.description}”: {money(transaction.amount)}
        {Number(transaction.refunded_amount ?? 0) > 0 &&
          `, já estornado ${money(transaction.refunded_amount!)}`}
        . O estorno entra na data em que o dinheiro volta; o mês da compra não muda.
      </p>
      <Field label="Valor devolvido (R$)" error={errors.amount?.message}>
        <input type="number" step="0.01" min="0.01" {...form.register('amount')} />
      </Field>
      <Field label="Data da devolução" error={errors.transaction_date?.message}>
        <input type="date" {...form.register('transaction_date')} />
      </Field>
      <Field label="Conta que recebe" error={errors.account?.message}>
        <select {...form.register('account')}>
          {(accounts.data ?? [])
            .filter((a) => a.is_active || a.id === transaction.account)
            .map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
        </select>
      </Field>
      <Field label="Situação" error={errors.status?.message}>
        <select {...form.register('status')}>
          <option value="paid">Já recebido</option>
          <option value="pending">Aguardando crédito</option>
        </select>
      </Field>
      <FormError message={form.formError} />
      <button className="primary" disabled={isSubmitting}>
        Registrar estorno
      </button>
    </form>
  )
}
