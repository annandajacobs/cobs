import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { MonthPoint } from '../api/types'
import { compactNumber, money, monthLabel } from '../lib/format'

export default function MonthlyChart({ points }: { points: MonthPoint[] }) {
  const data = points.map((p) => ({
    month: monthLabel(p.month),
    Receitas: Number(p.income),
    Despesas: Number(p.expense),
  }))
  const axis = { stroke: 'var(--muted)', fontSize: 12, tickLine: false }

  return (
    <>
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={data} barGap={2}>
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis dataKey="month" {...axis} />
          <YAxis {...axis} axisLine={false} tickFormatter={compactNumber} width={52} />
          <Tooltip
            formatter={(value) => money(Number(value))}
            cursor={{ fill: 'var(--border)', opacity: 0.4 }}
            contentStyle={{
              background: 'var(--surface)',
              border: '1px solid var(--border)',
              color: 'var(--text)',
            }}
            itemStyle={{ color: 'var(--text)' }}
          />
          <Legend
            itemSorter={null}
            formatter={(value) => <span style={{ color: 'var(--text)' }}>{value}</span>}
          />
          <Bar dataKey="Receitas" isAnimationActive={false} fill="var(--series-1)" radius={[4, 4, 0, 0]} maxBarSize={28} />
          <Bar dataKey="Despesas" isAnimationActive={false} fill="var(--series-2)" radius={[4, 4, 0, 0]} maxBarSize={28} />
        </BarChart>
      </ResponsiveContainer>
      <details>
        <summary>Ver como tabela</summary>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Mês</th>
                <th className="number">Receitas</th>
                <th className="number">Despesas</th>
                <th className="number">Resultado</th>
              </tr>
            </thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.month}>
                  <td>{monthLabel(p.month)}</td>
                  <td className="number">{money(p.income)}</td>
                  <td className="number">{money(p.expense)}</td>
                  <td className="number">{money(p.net)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  )
}
