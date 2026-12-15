import { lazy, Suspense, useState } from 'react'
import { Link } from 'react-router-dom'
import { useApiQuery } from '../api/hooks'
import type {
  Budget,
  ByCategory,
  MonthPoint,
  Page,
  Summary,
  Transaction,
} from '../api/types'
import { useAuth } from '../auth/context'
import { LevelBadge, Meter } from '../components/progress'
import { TransactionTable } from '../components/TransactionTable'
import { Empty, Loading, LoadError } from '../components/ui'
import { currentMonth, money, monthRange } from '../lib/format'

// A biblioteca de gráficos só é baixada quando o dashboard é aberto.
const MonthlyChart = lazy(() => import('../components/MonthlyChart'))

/** Orçamentos do mês; os mais consumidos primeiro. Falhas não travam o dashboard. */
function BudgetAlerts({ month }: { month: string }) {
  const budgets = useApiQuery<Budget[]>('/budgets/', { month })
  if (!budgets.data) return null
  const sorted = [...budgets.data].sort((a, b) => b.percentage - a.percentage)
  return (
    <section className="card">
      <h2>Orçamentos do mês</h2>
      {!sorted.length ? (
        <Empty>
          Nenhum orçamento definido. <Link to="/orcamentos">Definir limites</Link>
        </Empty>
      ) : (
        <ul className="bars">
          {sorted.map((b) => {
            const name = b.category_name ?? 'Geral'
            return (
              <li key={b.id}>
                <div>
                  <span className="grow">{name}</span>
                  <LevelBadge level={b.level} />
                  <span>
                    {money(b.spent)} de {money(b.amount)}
                  </span>
                </div>
                <Meter label={`Consumo de ${name}`} value={b.percentage} level={b.level} />
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="card">
      <p className="muted">{label}</p>
      <p className="figure">{money(value)}</p>
      {note && <p className="muted">{note}</p>}
    </div>
  )
}

export function DashboardPage() {
  const { user } = useAuth()
  const [selected, setSelected] = useState(currentMonth)
  const month = selected || currentMonth()

  const summary = useApiQuery<Summary>('/dashboard/summary/', { month })
  const categories = useApiQuery<ByCategory>('/dashboard/by-category/', { month })
  const monthly = useApiQuery<MonthPoint[]>('/dashboard/monthly/', {
    until: month,
    months: 6,
  })
  const recent = useApiQuery<Page<Transaction>>('/transactions/', {
    ...monthRange(month),
    page_size: 5,
  })

  const queries = [summary, categories, monthly, recent]
  const failed = queries.some((q) => q.isError)

  return (
    <>
      <header className="page-header">
        <h1>{user?.first_name ? `Olá, ${user.first_name}` : 'Dashboard'}</h1>
        <input
          type="month"
          aria-label="Mês de referência"
          value={month}
          onChange={(e) => setSelected(e.target.value)}
        />
      </header>

      {failed ? (
        <LoadError onRetry={() => queries.forEach((q) => q.refetch())} />
      ) : !summary.data || !categories.data || !monthly.data || !recent.data ? (
        <Loading />
      ) : (
        <>
          <div className="grid stats">
            <Stat
              label="Saldo atual"
              value={summary.data.total_balance}
              note={
                Number(summary.data.reserved_for_goals) > 0
                  ? `Previsto: ${money(summary.data.projected_balance)} · Livre de metas: ${money(summary.data.available_balance)}`
                  : `Previsto: ${money(summary.data.projected_balance)}`
              }
            />
            <Stat
              label="Receitas do mês"
              value={summary.data.income}
              note={`Mês anterior: ${money(summary.data.previous.income)}`}
            />
            <Stat
              label="Despesas do mês"
              value={summary.data.expense}
              note={
                Number(summary.data.refunds ?? 0) > 0
                  ? `Já descontados estornos de ${money(summary.data.refunds!)} · Mês anterior: ${money(summary.data.previous.expense)}`
                  : `Mês anterior: ${money(summary.data.previous.expense)}`
              }
            />
            <Stat
              label="Resultado do mês"
              value={summary.data.net}
              note={`A pagar: ${money(summary.data.pending_expense)} · A receber: ${money(summary.data.pending_income)}`}
            />
          </div>

          <div className="split">
            <section className="card">
              <h2>Receitas e despesas nos últimos 6 meses</h2>
              <Suspense fallback={<Loading />}>
                <MonthlyChart points={monthly.data} />
              </Suspense>
            </section>
            <section className="card">
              <h2>Despesas por categoria</h2>
              {!categories.data.categories.length ? (
                <Empty>Sem despesas realizadas neste mês.</Empty>
              ) : (
                <ul className="bars">
                  {categories.data.categories.map((c) => (
                    <li key={c.category_id ?? 'none'}>
                      <div>
                        <span className="dot" style={{ background: c.color }} />
                        <span className="grow">{c.name}</span>
                        <span>
                          {money(c.total)} · {c.percentage.toLocaleString('pt-BR')}%
                        </span>
                      </div>
                      <div className="bar" aria-hidden="true">
                        <span style={{ width: `${c.percentage}%` }} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          <BudgetAlerts month={month} />

          <section className="card">
            <h2>Movimentações recentes do mês</h2>
            {recent.data.results.length ? (
              <TransactionTable transactions={recent.data.results} />
            ) : (
              <Empty>Nenhuma movimentação neste mês.</Empty>
            )}
            <p>
              <Link to="/movimentacoes">Ver todas</Link>
            </p>
          </section>
        </>
      )}
    </>
  )
}
