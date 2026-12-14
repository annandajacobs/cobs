import type { ReactNode } from 'react'
import { STATUSES, type Transaction } from '../api/types'
import { money, monthLabel, shortDate } from '../lib/format'

const SIGN = { income: '+', expense: '−', transfer: '', refund: '+' } as const

export function TransactionTable({
  transactions,
  actions,
}: {
  transactions: Transaction[]
  actions?: (transaction: Transaction) => ReactNode
}) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Data</th>
            <th>Descrição</th>
            <th>Conta</th>
            <th>Categoria</th>
            <th>Situação</th>
            <th className="number">Valor</th>
            {actions && <th aria-label="Ações" />}
          </tr>
        </thead>
        <tbody>
          {transactions.map((t) => (
            <tr key={t.id}>
              <td>{shortDate(t.transaction_date)}</td>
              <td>
                {t.description}
                {Number(t.refunded_amount ?? 0) > 0 && (
                  <div className="muted">Estornado: {money(t.refunded_amount!)}</div>
                )}
              </td>
              <td>
                {t.account_name}
                {t.destination_account_name && ` → ${t.destination_account_name}`}
                {t.invoice_month && t.type !== 'transfer' && (
                  <div className="muted">Fatura {monthLabel(t.invoice_month.slice(0, 7))}</div>
                )}
              </td>
              <td>{t.type === 'transfer' ? 'Transferência' : (t.category_name ?? '—')}</td>
              <td>{STATUSES[t.status]}</td>
              <td className={`number ${t.type}`}>
                {SIGN[t.type]}
                {money(t.amount)}
              </td>
              {actions && (
                <td>
                  <div className="actions">{actions(t)}</div>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
