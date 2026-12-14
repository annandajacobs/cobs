import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { parseApiError } from '../api/client'
import { useAccounts, useCategories, useChange } from '../api/hooks'
import type { StatementLine } from '../api/types'
import { Field, FormError, Loading, LoadError } from '../components/ui'
import { money, monthLabel, plainDate } from '../lib/format'

function statusLabel({ status, match }: StatementLine) {
  if (status === 'imported') return 'Já importado'
  if (status === 'new') return 'Novo'
  return match?.status === 'pending' ? 'Pendente prevista' : 'Já lançado'
}

interface Row extends StatementLine {
  selected: boolean
  category: string
  /** `create`, `match`, `invoice` ou `transfer:<conta>`. */
  action: string
}

const toRow = (line: StatementLine): Row => ({
  ...line,
  selected: line.status !== 'imported',
  category: line.suggested_category ? String(line.suggested_category) : '',
  action:
    line.suggested_action === 'transfer'
      ? `transfer:${line.suggested_account}`
      : line.suggested_action,
})

/** O que a API precisa para cada ação. */
function payload(row: Row) {
  const [action, account] = row.action.split(':')
  const base = {
    external_id: row.external_id,
    date: row.date,
    amount: row.amount,
    type: row.type,
    description: row.description,
    action,
  }
  if (action === 'match') return { ...base, transaction: row.match!.id }
  if (action === 'transfer') return { ...base, counterpart: Number(account) }
  if (action === 'invoice') return { ...base, card: row.invoice!.card, month: row.invoice!.month }
  return { ...base, category: row.category ? Number(row.category) : null }
}

interface Result {
  created: number
  matched: number
  skipped: number
}

function errorText(error: unknown) {
  const { fields, message } = parseApiError(error)
  return [message, ...Object.values(fields)].filter(Boolean).join(' ')
}

/** Revisão das linhas lidas: nada é gravado até confirmar. */
function Review({
  account,
  initial,
  onDone,
}: {
  account: number
  initial: StatementLine[]
  onDone: (result: Result) => void
}) {
  const accounts = useAccounts()
  const categories = useCategories()
  const change = useChange()
  const [rows, setRows] = useState<Row[]>(() => initial.map(toRow))
  // Contas que podem ser a outra ponta de uma transferência.
  const others = (accounts.data ?? []).filter(
    (a) => a.id !== account && a.is_active && a.type !== 'credit_card',
  )
  const selected = rows.filter((row) => row.selected)

  const update = (index: number, values: Partial<Row>) =>
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...values } : row)))

  const confirm = () =>
    change.mutate(
      {
        method: 'post',
        url: '/imports/ofx/',
        data: { account, lines: selected.map(payload) },
      },
      { onSuccess: onDone },
    )

  return (
    <>
      <p className="muted">
        {rows.length} lançamentos no extrato, {selected.length} selecionados. Confira as
        sugestões: conciliar liga a linha a algo que já existe, sem criar outro lançamento.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th aria-label="Importar" />
              <th>Data</th>
              <th>Descrição</th>
              <th>O que fazer</th>
              <th>Categoria</th>
              <th>Situação</th>
              <th className="number">Valor</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={row.external_id}>
                <td>
                  <input
                    type="checkbox"
                    aria-label={`Importar ${row.description}`}
                    checked={row.selected}
                    disabled={row.status === 'imported'}
                    onChange={(e) => update(index, { selected: e.target.checked })}
                  />
                </td>
                <td>{plainDate(row.date)}</td>
                <td>{row.description}</td>
                <td>
                  <select
                    aria-label={`O que fazer com ${row.description}`}
                    value={row.action}
                    disabled={!row.selected}
                    onChange={(e) => update(index, { action: e.target.value })}
                  >
                    {row.match && (
                      <option value="match">
                        Conciliar com “{row.match.description}” ({plainDate(row.match.date)})
                      </option>
                    )}
                    {row.invoice && (
                      <option value="invoice">
                        Pagar fatura {row.invoice.card_name} {monthLabel(row.invoice.month)}
                      </option>
                    )}
                    <option value="create">
                      Criar {row.type === 'income' ? 'receita' : 'despesa'}
                    </option>
                    {others.map((a) => (
                      <option key={a.id} value={`transfer:${a.id}`}>
                        Transferência {row.type === 'income' ? 'de' : 'para'} {a.name}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  <select
                    aria-label={`Categoria de ${row.description}`}
                    value={row.action === 'create' ? row.category : ''}
                    disabled={!row.selected || row.action !== 'create'}
                    onChange={(e) => update(index, { category: e.target.value })}
                  >
                    <option value="">Sem categoria</option>
                    {(categories.data ?? [])
                      .filter((c) => c.type === row.type && c.is_active)
                      .map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name}
                        </option>
                      ))}
                  </select>
                </td>
                <td>{statusLabel(row)}</td>
                <td className={`number ${row.type}`}>
                  {row.type === 'income' ? '+' : '−'}
                  {money(row.amount)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <FormError message={change.error ? errorText(change.error) : ''} />
      <button
        type="button"
        className="primary"
        disabled={!selected.length || change.isPending}
        onClick={confirm}
      >
        Confirmar {selected.length} {selected.length === 1 ? 'linha' : 'linhas'}
      </button>
    </>
  )
}

export function ImportPage() {
  const accounts = useAccounts()
  const read = useChange()
  const [account, setAccount] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<{ account: number; lines: StatementLine[] } | null>(null)
  const [result, setResult] = useState<Result | null>(null)

  // Trocar conta ou arquivo descarta a prévia: ela vale só para o par lido.
  const reset = () => {
    setPreview(null)
    setResult(null)
    read.reset()
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!account || !file) return
    reset()
    const data = new FormData()
    data.append('account', account)
    data.append('file', file)
    read.mutate(
      { method: 'post', url: '/imports/ofx/preview/', data },
      {
        onSuccess: (response: { lines: StatementLine[] }) =>
          setPreview({ account: Number(account), lines: response.lines }),
      },
    )
  }

  if (accounts.isPending) return <Loading />
  if (accounts.isError) return <LoadError onRetry={() => accounts.refetch()} />

  return (
    <>
      <header className="page-header">
        <h1>Importar extrato</h1>
        <Link to="/movimentacoes">Voltar às movimentações</Link>
      </header>

      <form className="card" onSubmit={submit} noValidate>
        <Field label="Conta">
          <select
            value={account}
            onChange={(e) => {
              setAccount(e.target.value)
              reset()
            }}
          >
            <option value="">Selecione…</option>
            {accounts.data
              .filter((a) => a.is_active && a.type !== 'credit_card')
              .map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
          </select>
        </Field>
        <Field label="Arquivo OFX">
          <input
            type="file"
            accept=".ofx"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null)
              reset()
            }}
          />
        </Field>
        <FormError message={read.error ? errorText(read.error) : ''} />
        <button className="primary" disabled={!account || !file || read.isPending}>
          Ler extrato
        </button>
      </form>

      {result && (
        <p role="status">
          {result.created} {result.created === 1 ? 'lançamento criado' : 'lançamentos criados'}
          {result.matched > 0 && `, ${result.matched} conciliados`}
          {result.skipped > 0 && `, ${result.skipped} já importados`}.{' '}
          <Link to="/movimentacoes">Ver movimentações</Link>
        </p>
      )}
      {preview && (
        <Review
          account={preview.account}
          initial={preview.lines}
          onDone={(done) => {
            setPreview(null)
            setResult(done)
          }}
        />
      )}
    </>
  )
}
