import { Ban, Check, Pencil, Sparkles, Trash2, Undo2 } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { Link } from 'react-router-dom'
import { parseApiError } from '../api/client'
import { useAccounts, useApiQuery, useCategories, useChange } from '../api/hooks'
import { STATUSES, TRANSACTION_TYPES, type Page, type Transaction } from '../api/types'
import { TransactionForm } from '../components/TransactionForm'
import { TransactionTable } from '../components/TransactionTable'
import { AiCategorizeDialog } from '../components/AiCategorizeDialog'
import { BulkBar, BulkResultNotice, type BulkResult } from '../components/BulkBar'
import { Empty, FormError, IconButton, Loading, LoadError, Modal } from '../components/ui'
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
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [result, setResult] = useState<BulkResult | null>(null)
  const [categorizing, setCategorizing] = useState(false)
  const assistant = useApiQuery<{ enabled: boolean }>('/assistant/')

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

  // A seleção vale só para a página na tela; mudar de página ou filtro a limpa.
  const goTo = (next: number) => {
    setPage(next)
    setSelected(new Set())
  }
  // Parcelas saem só junto com a compra parcelada.
  const canSelect = (t: Transaction) => !t.installment_purchase
  const selectable = list.data?.results.filter(canSelect) ?? []
  const toggle = (id: number) => {
    const next = new Set(selected)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setSelected(next)
  }
  const toggleAll = () =>
    setSelected(
      selectable.every((t) => selected.has(t.id))
        ? new Set()
        : new Set(selectable.map((t) => t.id)),
    )

  const removeSelected = async () => {
    const count = selected.size
    const label = count === 1 ? '1 movimentação' : `${count} movimentações`
    if (!window.confirm(`Excluir ${label}? Esta ação não pode ser desfeita.`)) return
    const outcome = (await change.mutateAsync({
      method: 'post',
      url: '/transactions/bulk-delete/',
      data: { ids: [...selected] },
    })) as BulkResult
    setResult(outcome)
    setSelected(new Set())
    // Se a página ficou vazia, volta uma.
    if (outcome.deleted >= (list.data?.results.length ?? 0) && page > 1) setPage(page - 1)
  }

  const setStatus = (t: Transaction, status: Transaction['status']) =>
    change.mutate({ method: 'patch', url: `/transactions/${t.id}/`, data: { status } })

  // Excluir o último item de uma página deixaria a página inexistente.
  const remove = (t: Transaction) => {
    if (!window.confirm(`Excluir "${t.description}"?`)) return
    if (list.data?.results.length === 1 && page > 1) goTo(page - 1)
    change.mutate({ method: 'delete', url: `/transactions/${t.id}/` })
  }

  const filter = (name: keyof typeof filters) => ({
    value: filters[name],
    onChange: (e: { target: { value: string } }) => {
      setFilters({ ...filters, [name]: e.target.value })
      goTo(1)
    },
  })

  return (
    <>
      <header className="page-header">
        <h1>Movimentações</h1>
        <div className="actions">
          <Link className="button" to="/movimentacoes/importar">
            Importar extrato
          </Link>
          {assistant.data?.enabled && (
            <button type="button" className="with-icon" onClick={() => setCategorizing(true)}>
              <Sparkles size={16} aria-hidden="true" />
              Categorizar com IA
            </button>
          )}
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
            goTo(1)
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
      {result && <BulkResultNotice result={result} onClose={() => setResult(null)} />}

      {list.isPending ? (
        <Loading />
      ) : list.isError ? (
        <LoadError onRetry={() => list.refetch()} />
      ) : !list.data.results.length ? (
        <Empty>Nenhuma movimentação encontrada.</Empty>
      ) : (
        <section className="card">
          <BulkBar
            selectable={selectable.length}
            selected={selected.size}
            busy={change.isPending}
            onToggleAll={toggleAll}
            onClear={() => setSelected(new Set())}
            onDelete={() => removeSelected().catch(() => undefined)}
          />
          <TransactionTable
            transactions={list.data.results}
            selection={{ selected, canSelect, toggle }}
            actions={(t) => (
              <>
                {t.status === 'pending' && (
                  <>
                    <IconButton
                      label="Realizar"
                      icon={Check}
                      onClick={() => setStatus(t, 'paid')}
                    />
                    <IconButton
                      label="Cancelar"
                      icon={Ban}
                      onClick={() => {
                        if (window.confirm(`Cancelar "${t.description}"?`)) {
                          setStatus(t, 'cancelled')
                        }
                      }}
                    />
                  </>
                )}
                {t.type === 'expense' &&
                  t.status === 'paid' &&
                  Number(t.refunded_amount ?? 0) < Number(t.amount) && (
                    <IconButton label="Estornar" icon={Undo2} onClick={() => setRefunding(t)} />
                  )}
                <IconButton label="Editar" icon={Pencil} onClick={() => setEditing(t)} />
                {!t.installment_purchase && (
                  <IconButton label="Excluir" icon={Trash2} danger onClick={() => remove(t)} />
                )}
              </>
            )}
          />
          <footer className="pager">
            <button type="button" disabled={!list.data.previous} onClick={() => goTo(page - 1)}>
              Anterior
            </button>
            <span className="muted">
              Página {page} de {Math.ceil(list.data.count / PAGE_SIZE)} · {list.data.count}{' '}
              registros
            </span>
            <button type="button" disabled={!list.data.next} onClick={() => goTo(page + 1)}>
              Próxima
            </button>
          </footer>
        </section>
      )}

      {categorizing && <AiCategorizeDialog onClose={() => setCategorizing(false)} />}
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
          <TransactionForm transaction={editing === 'new' ? undefined : editing} onDone={close} />
        </Modal>
      )}
    </>
  )
}
