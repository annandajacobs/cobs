import { CircleAlert, CircleCheck, Clock, Hourglass } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { z } from 'zod'
import { useAccounts, useApiQuery, useChange } from '../api/hooks'
import type { Invoice, InvoiceDetail, InvoiceStatus } from '../api/types'
import { TransactionTable } from '../components/TransactionTable'
import { Empty, Field, FormError, Loading, LoadError, Modal } from '../components/ui'
import { useApiForm } from '../components/useApiForm'
import { dateInput, money, monthLabel, plainDate } from '../lib/format'

const STATUS = {
  open: { label: 'Aberta', icon: Clock, tone: 'ok' },
  closed: { label: 'Fechada', icon: Hourglass, tone: 'warning' },
  overdue: { label: 'Vencida', icon: CircleAlert, tone: 'exceeded' },
  paid: { label: 'Paga', icon: CircleCheck, tone: 'ok' },
} as const satisfies Record<InvoiceStatus, object>

/** Situação da fatura com ícone e texto: a cor nunca é a única pista. */
function StatusBadge({ status }: { status: InvoiceStatus }) {
  const { label, icon: Icon, tone } = STATUS[status]
  return (
    <span className={`level ${tone}`}>
      <Icon size={16} aria-hidden="true" />
      {label}
    </span>
  )
}

const schema = z.object({
  account: z.string().min(1, 'Selecione a conta que paga.'),
  payment_date: z.string().min(1, 'Informe a data do pagamento.'),
})

function PayForm({
  cardId,
  invoice,
  onDone,
}: {
  cardId: string
  invoice: Invoice
  onDone: () => void
}) {
  const accounts = useAccounts()
  const change = useChange(onDone)
  const form = useApiForm(schema, {
    account: '',
    payment_date: dateInput(new Date()),
  })
  const { errors, isSubmitting } = form.formState

  if (accounts.isPending) return <Loading />

  return (
    <form
      noValidate
      onSubmit={form.submit((values) =>
        change.mutateAsync({
          method: 'post',
          url: `/accounts/${cardId}/invoices/${invoice.month}/pay/`,
          data: {
            account: Number(values.account),
            payment_date: new Date(`${values.payment_date}T12:00:00`).toISOString(),
          },
        }),
      )}
    >
      <p>
        Será paga a fatura de {monthLabel(invoice.month)}:{' '}
        <strong>{money(invoice.remaining)}</strong>. É uma transferência da conta escolhida para o
        cartão, não uma nova despesa.
      </p>
      <Field label="Conta que paga" error={errors.account?.message}>
        <select {...form.register('account')}>
          <option value="">Selecione…</option>
          {(accounts.data ?? [])
            .filter((a) => a.is_active && a.type !== 'credit_card')
            .map((a) => (
              <option key={a.id} value={a.id}>
                {a.name} ({money(a.current_balance)})
              </option>
            ))}
        </select>
      </Field>
      <Field label="Data do pagamento" error={errors.payment_date?.message}>
        <input type="date" {...form.register('payment_date')} />
      </Field>
      <FormError message={form.formError} />
      <button className="primary" disabled={isSubmitting}>
        Pagar fatura
      </button>
    </form>
  )
}

function InvoiceCharges({ cardId, month }: { cardId: string; month: string }) {
  const detail = useApiQuery<InvoiceDetail>(`/accounts/${cardId}/invoices/${month}/`)
  if (detail.isPending) return <Loading />
  if (detail.isError) return <LoadError onRetry={() => detail.refetch()} />
  const { charges, payments } = detail.data
  return (
    <>
      {charges.length ? (
        <TransactionTable transactions={charges} />
      ) : (
        <Empty>Nenhuma compra nesta fatura.</Empty>
      )}
      {payments.length > 0 && (
        <>
          <h3>Pagamentos</h3>
          <TransactionTable transactions={payments} />
        </>
      )}
    </>
  )
}

export function InvoicesPage() {
  const { id = '' } = useParams()
  const accounts = useAccounts()
  const invoices = useApiQuery<Invoice[]>(`/accounts/${id}/invoices/`)
  const [viewing, setViewing] = useState<Invoice | null>(null)
  const [paying, setPaying] = useState<Invoice | null>(null)
  const card = accounts.data?.find((a) => String(a.id) === id)

  return (
    <>
      <header className="page-header">
        <h1>Faturas{card && `: ${card.name}`}</h1>
        <Link className="button" to="/cartoes">
          Voltar aos cartões
        </Link>
      </header>

      {card?.available_limit != null && (
        <p className="muted">
          Limite disponível {money(card.available_limit)} de {money(card.credit_limit!)} · fecha dia{' '}
          {card.closing_day} · vence dia {card.due_day}
        </p>
      )}

      {invoices.isPending ? (
        <Loading />
      ) : invoices.isError ? (
        <LoadError onRetry={() => invoices.refetch()} />
      ) : (
        <ul className="grid">
          {invoices.data.map((invoice) => (
            <li key={invoice.month} className="card">
              <h2>Fatura de {monthLabel(invoice.month)}</h2>
              <StatusBadge status={invoice.status} />
              <p className="figure">{money(invoice.total)}</p>
              <p className="muted">
                Fecha em {plainDate(invoice.closing_date)} · Vence em {plainDate(invoice.due_date)}
              </p>
              <p className="muted">
                {invoice.charges_count} {invoice.charges_count === 1 ? 'compra' : 'compras'}
                {Number(invoice.paid_amount) > 0 && ` · Pago: ${money(invoice.paid_amount)}`}
                {Number(invoice.remaining) > 0 && ` · Falta: ${money(invoice.remaining)}`}
              </p>
              <div className="actions">
                <button type="button" onClick={() => setViewing(invoice)}>
                  Ver compras
                </button>
                {Number(invoice.remaining) > 0 && (
                  <button type="button" className="primary" onClick={() => setPaying(invoice)}>
                    Pagar fatura
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      {viewing && (
        <Modal
          title={`Fatura de ${monthLabel(viewing.month)}`}
          onClose={() => setViewing(null)}
          wide
        >
          <InvoiceCharges cardId={id} month={viewing.month} />
        </Modal>
      )}
      {paying && (
        <Modal title="Pagar fatura" onClose={() => setPaying(null)}>
          <PayForm cardId={id} invoice={paying} onDone={() => setPaying(null)} />
        </Modal>
      )}
    </>
  )
}
