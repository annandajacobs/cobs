import { useState } from 'react'
import { useWatch } from 'react-hook-form'
import { z } from 'zod'
import { parseApiError } from '../api/client'
import { useAccounts, useApiQuery, useCategories, useChange } from '../api/hooks'
import type { InstallmentPurchase, Page } from '../api/types'
import { Meter } from '../components/progress'
import { TransactionTable } from '../components/TransactionTable'
import { Empty, Field, FormError, Loading, LoadError, Modal } from '../components/ui'
import { useApiForm } from '../components/useApiForm'
import { dateInput, money, MONEY_PATTERN, plainDate, shortDate, splitAmount } from '../lib/format'

const schema = z
  .object({
    description: z.string().trim().min(1, 'Informe a descrição.').max(180),
    total_amount: z.string().regex(MONEY_PATTERN, 'Informe um valor válido.'),
    installment_count: z
      .string()
      .regex(/^\d+$/, 'Informe a quantidade.')
      .refine((v) => Number(v) >= 2 && Number(v) <= 360, 'Use de 2 a 360 parcelas.'),
    first_due_date: z.string().min(1, 'Informe o primeiro vencimento.'),
    account: z.string().min(1, 'Selecione a conta.'),
    category: z.string(),
  })
  .refine((v) => Number(v.total_amount) * 100 >= Number(v.installment_count), {
    path: ['total_amount'],
    message: 'O valor total deve permitir ao menos R$ 0,01 por parcela.',
  })

/** Resumo das parcelas, com os centavos extras nas primeiras. */
function preview(total: string, count: string) {
  const parts = Number(count)
  if (!MONEY_PATTERN.test(total) || !(parts >= 2 && parts <= 360)) return ''
  const amounts = splitAmount(Number(total), parts)
  if (amounts[parts - 1] <= 0) return ''
  const extra = amounts.filter((a) => a !== amounts[parts - 1]).length
  return extra
    ? `${extra}x de ${money(amounts[0])} e ${parts - extra}x de ${money(amounts[parts - 1])}`
    : `${parts}x de ${money(amounts[0])}`
}

function PurchaseForm({ onDone }: { onDone: () => void }) {
  const accounts = useAccounts()
  const categories = useCategories()
  const change = useChange(onDone)
  const form = useApiForm(schema, {
    description: '',
    total_amount: '',
    installment_count: '2',
    first_due_date: dateInput(new Date()),
    account: '',
    category: '',
  })
  const { errors, isSubmitting } = form.formState
  const [total, count] = useWatch({
    control: form.control,
    name: ['total_amount', 'installment_count'],
  })
  const summary = preview(total, count)
  const accountId = useWatch({ control: form.control, name: 'account' })
  const card = accounts.data?.find((a) => String(a.id) === accountId && a.type === 'credit_card')

  if (accounts.isPending || categories.isPending) return <Loading />

  return (
    <form
      noValidate
      onSubmit={form.submit((values) =>
        change.mutateAsync({
          method: 'post',
          url: '/installments/',
          data: {
            ...values,
            installment_count: Number(values.installment_count),
            account: Number(values.account),
            category: values.category ? Number(values.category) : null,
          },
        }),
      )}
    >
      <Field label="Descrição" error={errors.description?.message}>
        <input {...form.register('description')} />
      </Field>
      <Field label="Valor total (R$)" error={errors.total_amount?.message}>
        <input type="number" step="0.01" min="0.02" {...form.register('total_amount')} />
      </Field>
      <Field label="Quantidade de parcelas" error={errors.installment_count?.message}>
        <input type="number" min="2" max="360" {...form.register('installment_count')} />
      </Field>
      {summary && (
        <p className="muted" role="status">
          {summary}
        </p>
      )}
      <Field
        label={card ? 'Data da compra' : 'Vencimento da primeira parcela'}
        error={errors.first_due_date?.message}
      >
        <input type="date" {...form.register('first_due_date')} />
      </Field>
      <Field label="Conta ou cartão" error={errors.account?.message}>
        <select {...form.register('account')}>
          <option value="">Selecione…</option>
          {(accounts.data ?? [])
            .filter((a) => a.is_active)
            .map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
                {a.type === 'credit_card' && ` (limite livre ${money(a.available_limit ?? 0)})`}
              </option>
            ))}
        </select>
      </Field>
      <Field label="Categoria" error={errors.category?.message}>
        <select {...form.register('category')}>
          <option value="">Sem categoria</option>
          {(categories.data ?? [])
            .filter((c) => c.type === 'expense' && c.is_active)
            .map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
        </select>
      </Field>
      <p className="muted">
        {card
          ? `Cada parcela cai em uma fatura de ${card.name}, a partir da fatura da compra. O valor total consome o limite agora e volta conforme as faturas são pagas.`
          : 'Cada parcela vira uma despesa pendente no mês do vencimento. O valor total não é lançado de uma vez.'}
      </p>
      <FormError message={form.formError} />
      <button className="primary" disabled={isSubmitting}>
        Salvar
      </button>
    </form>
  )
}

function Installments({ purchase }: { purchase: InstallmentPurchase }) {
  const detail = useApiQuery<InstallmentPurchase>(`/installments/${purchase.id}/`)
  const change = useChange()
  if (detail.isPending) return <Loading />
  if (detail.isError) return <LoadError onRetry={() => detail.refetch()} />
  return (
    <>
      <FormError message={change.error ? parseApiError(change.error).message : ''} />
      <TransactionTable
        transactions={detail.data.installments ?? []}
        actions={(t) =>
          t.status === 'pending' && (
            <button
              type="button"
              onClick={() =>
                change.mutate({
                  method: 'patch',
                  url: `/transactions/${t.id}/`,
                  data: { status: 'paid' },
                })
              }
            >
              Pagar
            </button>
          )
        }
      />
    </>
  )
}

export function InstallmentsPage() {
  const purchases = useApiQuery<Page<InstallmentPurchase>>('/installments/', {
    page_size: 100,
  })
  const change = useChange()
  const [creating, setCreating] = useState(false)
  const [viewing, setViewing] = useState<InstallmentPurchase | null>(null)

  return (
    <>
      <header className="page-header">
        <h1>Parcelamentos</h1>
        <button type="button" className="primary" onClick={() => setCreating(true)}>
          Nova compra parcelada
        </button>
      </header>
      <FormError message={change.error ? parseApiError(change.error).message : ''} />

      {purchases.isPending ? (
        <Loading />
      ) : purchases.isError ? (
        <LoadError onRetry={() => purchases.refetch()} />
      ) : !purchases.data.results.length ? (
        <Empty>Nenhuma compra parcelada.</Empty>
      ) : (
        <ul className="grid">
          {purchases.data.results.map((p) => {
            const settled = p.paid_count + p.cancelled_count
            return (
              <li key={p.id} className="card">
                <h2>{p.description}</h2>
                <p className="muted">
                  {money(p.total_amount)} em {p.installment_count}x · {p.account_name}
                  {p.category_name && ` · ${p.category_name}`}
                </p>
                <Meter
                  label={`Parcelas pagas de ${p.description}`}
                  value={Math.round((p.paid_count / p.installment_count) * 100)}
                />
                <p>
                  {p.paid_count} de {p.installment_count} pagas · {money(p.paid_amount)}
                </p>
                <p className="muted">
                  {p.pending_count
                    ? `${p.pending_count} pendentes (${money(p.pending_amount)}) · próxima em ${shortDate(p.next_due_date!)}`
                    : settled === p.installment_count
                      ? 'Sem parcelas pendentes'
                      : `Primeira parcela: ${plainDate(p.first_due_date)}`}
                  {p.cancelled_count > 0 && ` · ${p.cancelled_count} canceladas`}
                </p>
                <div className="actions">
                  <button type="button" onClick={() => setViewing(p)}>
                    Parcelas
                  </button>
                  {p.pending_count > 0 && (
                    <button
                      type="button"
                      onClick={() => {
                        if (window.confirm('Cancelar as parcelas pendentes desta compra?')) {
                          change.mutate({
                            method: 'post',
                            url: `/installments/${p.id}/cancel/`,
                          })
                        }
                      }}
                    >
                      Cancelar restantes
                    </button>
                  )}
                  <button
                    type="button"
                    className="danger"
                    onClick={() => {
                      if (window.confirm(`Excluir "${p.description}" e todas as parcelas?`)) {
                        change.mutate({
                          method: 'delete',
                          url: `/installments/${p.id}/`,
                        })
                      }
                    }}
                  >
                    Excluir
                  </button>
                </div>
              </li>
            )
          })}
        </ul>
      )}

      {creating && (
        <Modal title="Nova compra parcelada" onClose={() => setCreating(false)}>
          <PurchaseForm onDone={() => setCreating(false)} />
        </Modal>
      )}
      {viewing && (
        <Modal title={`Parcelas: ${viewing.description}`} onClose={() => setViewing(null)} wide>
          <Installments purchase={viewing} />
        </Modal>
      )}
    </>
  )
}
