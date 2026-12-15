import type { ReactNode } from 'react'
import { STATUSES, type Transaction } from '../api/types'
import { money, monthLabel, shortDate } from '../lib/format'

const SIGN = { income: '+', expense: '−', transfer: '', refund: '+' } as const

/** Seleção de linhas para ações em lote. */
export interface Selection {
  selected: ReadonlySet<number>
  canSelect: (transaction: Transaction) => boolean
  toggle: (id: number) => void
}

export function TransactionTable({
  transactions,
  actions,
  selection,
}: {
  transactions: Transaction[]
  actions?: (transaction: Transaction) => ReactNode
  selection?: Selection
}) {
  return (
    <div className="table-wrap">
      <table className={selection ? 'cards selectable' : 'cards'}>
        <thead>
          <tr>
            {selection && <th aria-label="Seleção" />}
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
            <tr key={t.id} className={selection?.selected.has(t.id) ? 'selected' : undefined}>
              {selection && (
                <td className="c-select">
                  {selection.canSelect(t) && (
                    <input
                      type="checkbox"
                      aria-label={`Selecionar "${t.description}"`}
                      checked={selection.selected.has(t.id)}
                      onChange={() => selection.toggle(t.id)}
                    />
                  )}
                </td>
              )}
              <td className="c-date">{shortDate(t.transaction_date)}</td>
              <td className="c-desc">
                {t.description}
                {Number(t.refunded_amount ?? 0) > 0 && (
                  <div className="muted">Estornado: {money(t.refunded_amount!)}</div>
                )}
              </td>
              <td className="c-account">
                {t.account_name}
                {t.destination_account_name && ` → ${t.destination_account_name}`}
                {t.invoice_month && t.type !== 'transfer' && (
                  <div className="muted">Fatura {monthLabel(t.invoice_month.slice(0, 7))}</div>
                )}
              </td>
              <td className="c-category">
                {t.type === 'transfer' ? 'Transferência' : (t.category_name ?? '—')}
              </td>
              <td className="c-status">
                <span className={`badge ${t.status}`}>{STATUSES[t.status]}</span>
              </td>
              <td className={`number c-value ${t.type}`}>
                {SIGN[t.type]}
                {money(t.amount)}
              </td>
              {actions && (
                <td className="c-actions">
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
