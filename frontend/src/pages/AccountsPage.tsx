import { useState } from 'react'
import { Link } from 'react-router-dom'
import { parseApiError } from '../api/client'
import { useAccounts, useChange } from '../api/hooks'
import { ACCOUNT_TYPES, type Account } from '../api/types'
import { AccountForm } from '../components/AccountForm'
import { Empty, FormError, Loading, LoadError, Modal } from '../components/ui'
import { money } from '../lib/format'

export function AccountsPage() {
  const accounts = useAccounts()
  const remove = useChange()
  const list = accounts.data?.filter((a) => a.type !== 'credit_card')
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
      <p className="muted">
        Contas correntes, poupanças, dinheiro e carteiras digitais. Cartões de crédito ficam em{' '}
        <Link to="/cartoes">Cartões</Link>.
      </p>
      <FormError message={remove.error ? parseApiError(remove.error).message : ''} />

      {accounts.isPending ? (
        <Loading />
      ) : accounts.isError ? (
        <LoadError onRetry={() => accounts.refetch()} />
      ) : !list?.length ? (
        <Empty>Cadastre sua primeira conta para começar.</Empty>
      ) : (
        <ul className="grid">
          {list.map((account) => (
            <li key={account.id} className={account.is_active ? 'card' : 'card inactive'}>
              <h2>{account.name}</h2>
              <p className="muted">
                {ACCOUNT_TYPES[account.type]}
                {account.institution && ` · ${account.institution}`}
                {!account.is_active && ' · Inativa'}
              </p>
              <p className="figure">{money(account.current_balance)}</p>
              <p className="muted">Previsto: {money(account.projected_balance)}</p>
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
          <AccountForm
            kind="account"
            account={editing === 'new' ? undefined : editing}
            onDone={close}
          />
        </Modal>
      )}
    </>
  )
}
