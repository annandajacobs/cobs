import { useState } from 'react'
import { Link } from 'react-router-dom'
import { parseApiError } from '../api/client'
import { useAccounts, useChange } from '../api/hooks'
import type { Account } from '../api/types'
import { AccountForm } from '../components/AccountForm'
import { Meter } from '../components/progress'
import { Empty, FormError, Loading, LoadError, Modal } from '../components/ui'
import { money } from '../lib/format'

/** Limite do cartão: o total das compras (parcelas futuras incluídas) o consome. */
function CardSummary({ account }: { account: Account }) {
  const limit = Number(account.credit_limit)
  const used = Number(account.used_limit)
  const percent = limit > 0 ? Math.round((used / limit) * 100) : 0
  return (
    <>
      <p className="figure">{money(account.available_limit ?? 0)}</p>
      <p className="muted">Limite disponível de {money(limit)}</p>
      <Meter
        label={`Limite usado de ${account.name}`}
        value={percent}
        level={percent > 100 ? 'exceeded' : percent >= 80 ? 'warning' : 'ok'}
      />
      <p className="muted">
        Em uso: {money(used)} · Fecha dia {account.closing_day} · Vence dia {account.due_day}
      </p>
      <p>
        <Link className="button" to={`/cartoes/${account.id}/faturas`}>
          Ver faturas
        </Link>
      </p>
    </>
  )
}

export function CardsPage() {
  const accounts = useAccounts()
  const remove = useChange()
  const [editing, setEditing] = useState<Account | 'new' | null>(null)
  const close = () => setEditing(null)
  const cards = accounts.data?.filter((a) => a.type === 'credit_card')

  return (
    <>
      <header className="page-header">
        <h1>Cartões</h1>
        <button type="button" className="primary" onClick={() => setEditing('new')}>
          Novo cartão
        </button>
      </header>
      <p className="muted">
        Compras no cartão entram na fatura e consomem o limite. A fatura é paga a partir de uma
        conta, em Ver faturas.
      </p>
      <FormError message={remove.error ? parseApiError(remove.error).message : ''} />

      {accounts.isPending ? (
        <Loading />
      ) : accounts.isError ? (
        <LoadError onRetry={() => accounts.refetch()} />
      ) : !cards?.length ? (
        <Empty>
          Nenhum cartão cadastrado. Cadastre um para registrar compras, acompanhar o limite e
          importar faturas.
        </Empty>
      ) : (
        <ul className="grid">
          {cards.map((card) => (
            <li key={card.id} className={card.is_active ? 'card' : 'card inactive'}>
              <h2>{card.name}</h2>
              <p className="muted">
                Cartão de crédito
                {card.institution && ` · ${card.institution}`}
                {!card.is_active && ' · Inativo'}
              </p>
              <CardSummary account={card} />
              <div className="actions">
                <button type="button" onClick={() => setEditing(card)}>
                  Editar
                </button>
                <button
                  type="button"
                  className="danger"
                  onClick={() => {
                    if (window.confirm(`Excluir o cartão "${card.name}"?`)) {
                      remove.mutate({ method: 'delete', url: `/accounts/${card.id}/` })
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
        <Modal title={editing === 'new' ? 'Novo cartão' : 'Editar cartão'} onClose={close}>
          <AccountForm
            kind="card"
            account={editing === 'new' ? undefined : editing}
            onDone={close}
          />
        </Modal>
      )}
    </>
  )
}
