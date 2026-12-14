import { lazy, Suspense, useState } from 'react'
import { Link } from 'react-router-dom'
import { parseApiError } from '../api/client'
import { useAccounts, useApiQuery, useCategories, useChange } from '../api/hooks'
import {
  STATUSES,
  TRANSACTION_TYPES,
  type Page,
  type Transaction,
} from '../api/types'
import { TransactionForm } from '../components/TransactionForm'
import { TransactionTable } from '../components/TransactionTable'
import { Empty, FormError, Loading, LoadError, Modal } from '../components/ui'
import { currentMonth, monthRange } from '../lib/format'

const PAGE_SIZE = 20

// Formulário de estorno é baixado só quando usado.
const RefundForm = lazy(() =>
  import('../components/RefundForm').then((m) => ({ default: m.RefundForm })),
)

export function TransactionsPage() {
  const [month, setMonth] = useState(currentMonth)
  const [filters, setFilters] = useState({
    type: '',
    status: '',
    account: '',
    category: '',
    search: '',
  })
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState<Transaction | 'new' | null>(null)
  const [refunding, setRefunding] = useState<Transaction | null>(null)

  const accounts = useAccounts()
  const categories = useCategories()
  const change = useChange()
  const params = Object.fromEntries(
    Object.entries({
      ...filters,
      ...(month ? monthRange(month) : {}),
      page,
      page_size: PAGE_SIZE,
    }).filter(([, value]) => value !== ''),
  )
  const list = useApiQuery<Page<Transaction>>('/transactions/', params)
  const close = () => setEditing(null)

  const setStatus = (t: Transaction, status: Transaction['status']) =>
    change.mutate({ method: 'patch', url: `/transactions/${t.id}/`, data: { status } })

  // Excluir o último item de uma página deixaria a página inexistente.
  const remove = (t: Transaction) => {
    if (!window.confirm(`Excluir "${t.description}"?`)) return
    if (list.data?.results.length === 1 && page > 1) setPage(page - 1)
    change.mutate({ method: 'delete', url: `/transactions/${t.id}/` })
  }

  const filter = (name: keyof typeof filters) => ({
    value: filters[name],
    onChange: (e: { target: { value: string } }) => {
      setFilters({ ...filters, [name]: e.target.value })
      setPage(1)
    },
  })

  return (
    <>
      <header className="page-header">
        <h1>Movimentações</h1>
        <div className="actions">
          <Link to="/movimentacoes/importar">Importar extrato</Link>
          <button type="button" className="primary" onClick={() => setEditing('new')}>
            Nova movimentação
          </button>
        </div>
      </header>

      <div className="filters">
        <input
          type="month"
          aria-label="Mês"
          value={month}
          onChange={(e) => {
            setMonth(e.target.value)
            setPage(1)
          }}
        />
        <select aria-label="Tipo" {...filter('type')}>
          <option value="">Todos os tipos</option>
          {Object.entries(TRANSACTION_TYPES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <select aria-label="Situação" {...filter('status')}>
          <option value="">Todas as situações</option>
          {Object.entries(STATUSES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <select aria-label="Conta" {...filter('account')}>
          <option value="">Todas as contas</option>
          {accounts.data?.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
        <select aria-label="Categoria" {...filter('category')}>
          <option value="">Todas as categorias</option>
          {categories.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <input type="search" placeholder="Buscar descrição" {...filter('search')} />
      </div>

      <FormError message={change.error ? parseApiError(change.error).message : ''} />

      {list.isPending ? (
        <Loading />
      ) : list.isError ? (
        <LoadError onRetry={() => list.refetch()} />
      ) : !list.data.results.length ? (
        <Empty>Nenhuma movimentação encontrada.</Empty>
      ) : (
        <section className="card">
          <TransactionTable
            transactions={list.data.results}
            actions={(t) => (
              <>
                {t.status === 'pending' && (
                  <>
                    <button type="button" onClick={() => setStatus(t, 'paid')}>
                      Realizar
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        if (window.confirm(`Cancelar "${t.description}"?`)) {
                          setStatus(t, 'cancelled')
                        }
                      }}
                    >
                      Cancelar
                    </button>
                  </>
                )}
                {t.type === 'expense' &&
                  t.status === 'paid' &&
                  Number(t.refunded_amount ?? 0) < Number(t.amount) && (
                    <button type="button" onClick={() => setRefunding(t)}>
                      Estornar
                    </button>
                  )}
                <button type="button" onClick={() => setEditing(t)}>
                  Editar
                </button>
                {!t.installment_purchase && (
                  <button type="button" className="danger" onClick={() => remove(t)}>
                    Excluir
                  </button>
                )}
              </>
            )}
          />
          <footer className="pager">
            <button
              type="button"
              disabled={!list.data.previous}
              onClick={() => setPage(page - 1)}
            >
              Anterior
            </button>
            <span className="muted">
              Página {page} de {Math.ceil(list.data.count / PAGE_SIZE)} ·{' '}
              {list.data.count} registros
            </span>
            <button
              type="button"
              disabled={!list.data.next}
              onClick={() => setPage(page + 1)}
            >
              Próxima
            </button>
          </footer>
        </section>
      )}

      {refunding && (
        <Modal title="Registrar estorno" onClose={() => setRefunding(null)}>
          <Suspense fallback={<Loading />}>
            <RefundForm transaction={refunding} onDone={() => setRefunding(null)} />
          </Suspense>
        </Modal>
      )}
      {editing && (
        <Modal
          title={editing === 'new' ? 'Nova movimentação' : 'Editar movimentação'}
          onClose={close}
        >
          <TransactionForm
            transaction={editing === 'new' ? undefined : editing}
            onDone={close}
          />
        </Modal>
      )}
    </>
  )
}
