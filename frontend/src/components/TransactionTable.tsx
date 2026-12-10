import type { ReactNode } from 'react'
import { STATUSES, type Transaction } from '../api/types'
import { money, shortDate } from '../lib/format'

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
