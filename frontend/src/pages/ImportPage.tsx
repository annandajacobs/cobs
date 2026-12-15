import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import axios from 'axios'
import { useMutation } from '@tanstack/react-query'
import { Sparkles } from 'lucide-react'
import { api, parseApiError } from '../api/client'
import { useAccounts, useApiQuery, useCategories, useChange } from '../api/hooks'
import type { StatementLine } from '../api/types'
import { CategoryPicker } from '../components/CategoryPicker'
import { categoryPayload, NEW, newNames, suggestionValue, type Suggestion } from '../lib/categories'
import { Field, FormError, Loading, LoadError } from '../components/ui'
import { money, monthLabel, plainDate } from '../lib/format'

function statusLabel({ status, match }: StatementLine) {
  if (status === 'imported') return 'Já importado'
  if (status === 'new') return 'Novo'
  if (status === 'possible_duplicate') return 'Possível duplicata'
  return match?.status === 'pending' ? 'Pendente prevista' : 'Já lançado'
}

interface Row extends StatementLine {
  selected: boolean
  /** Id de uma categoria existente, `new:<nome>` ou vazio. */
  category: string
  /** A categoria atual veio da IA e o usuário ainda não a trocou. */
  byAi: boolean
  /** `create`, `match`, `invoice`, `transfer:<conta>`, `refund:<compra>` ou vazio. */
  action: string
}

function initialAction(line: StatementLine) {
  if (line.suggested_action === 'transfer') return `transfer:${line.suggested_account}`
  if (line.suggested_action === 'refund') return `refund:${line.refunds[0].id}`
  return line.suggested_action ?? ''
}

// Possíveis duplicatas e linhas sem ação óbvia ficam a critério do usuário.
const toRow = (line: StatementLine): Row => ({
  ...line,
  selected: (line.status === 'new' || line.status === 'match') && line.suggested_action !== null,
  category: line.suggested_category ? String(line.suggested_category) : '',
  byAi: false,
  action: initialAction(line),
})

/** Linhas que serão criadas sem categoria: são as enviadas à IA. */
const uncategorized = (row: Row) => row.selected && row.action === 'create' && !row.category

/** O que a API precisa para cada ação. */
function payload(row: Row) {
  const [action, target] = row.action.split(':')
  const base = {
    external_id: row.external_id,
    date: row.date,
    amount: row.amount,
    type: row.type,
    description: row.description,
    action,
  }
  if (action === 'match') return { ...base, transaction: row.match!.id }
  if (action === 'transfer') return { ...base, counterpart: Number(target) }
  if (action === 'refund') return { ...base, transaction: Number(target) }
  if (action === 'invoice') return { ...base, card: row.invoice!.card, month: row.invoice!.month }
  return { ...base, ...categoryPayload(row.category) }
}

interface Result {
  created: number
  matched: number
  skipped: number
}

function errorText(error: unknown) {
  const { fields, message } = parseApiError(error)
  delete fields.columns
  return [message, ...Object.values(fields)].filter(Boolean).join(' ')
}

/** Revisão das linhas lidas: nada é gravado até confirmar. */
function Review({
  account,
  isCard,
  invoiceMonth,
  initial,
  onDone,
}: {
  account: number
  isCard: boolean
  invoiceMonth: string
  initial: StatementLine[]
  onDone: (result: Result) => void
}) {
  const accounts = useAccounts()
  const categories = useCategories()
  const change = useChange()
  const assistant = useApiQuery<{ enabled: boolean }>('/assistant/')
  const [rows, setRows] = useState<Row[]>(() => initial.map(toRow))
  const [aiNote, setAiNote] = useState('')
  // Linhas já enviadas à IA: as que ficaram sem sugestão não são reenviadas.
  const [tried, setTried] = useState<Set<string>>(() => new Set())
  const suggest = useMutation({
    mutationFn: async (targets: Row[]) =>
      (
        await api.post<{ suggestions: Suggestion[] }>('/assistant/categorize/', {
          lines: targets.map(({ description, type, amount }) => ({ description, type, amount })),
        })
      ).data.suggestions,
    onSuccess: (suggestions, targets) => {
      setTried((current) => new Set([...current, ...targets.map((row) => row.external_id)]))
      const chosen = new Map<string, string>()
      targets.forEach((row, i) => {
        const value = suggestions[i] ? suggestionValue(suggestions[i]) : ''
        if (value) chosen.set(row.external_id, value)
      })
      // Só preenche o que continua sem categoria: escolhas feitas enquanto a
      // IA respondia prevalecem.
      setRows((current) =>
        current.map((row) =>
          chosen.has(row.external_id) && uncategorized(row)
            ? { ...row, category: chosen.get(row.external_id)!, byAi: true }
            : row,
        ),
      )
      const created = new Set([...chosen.values()].filter((v) => v.startsWith(NEW))).size
      setAiNote(
        chosen.size === 0
          ? 'A IA não encontrou categorias para essas linhas.'
          : `A IA sugeriu categoria para ${chosen.size} de ${targets.length} ${
              targets.length === 1 ? 'linha' : 'linhas'
            }${
              created
                ? `, com ${created} ${created === 1 ? 'categoria nova' : 'categorias novas'}`
                : ''
            }. Confira antes de confirmar.`,
      )
    },
  })
  const pending = rows.filter((row) => uncategorized(row) && !tried.has(row.external_id))
  // Contas que podem ser a outra ponta de uma transferência.
  const others = (accounts.data ?? []).filter(
    (a) => a.id !== account && a.is_active && a.type !== 'credit_card',
  )
  const selected = rows.filter((row) => row.selected)
  const undecided = selected.some((row) => !row.action)

  const update = (index: number, values: Partial<Row>) =>
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...values } : row)))

  const confirm = () =>
    change.mutate(
      {
        method: 'post',
        url: '/imports/',
        data: {
          account,
          invoice_month: invoiceMonth || null,
          lines: selected.map(payload),
        },
      },
      { onSuccess: onDone },
    )

  return (
    <>
      <p className="muted">
        {rows.length} lançamentos no extrato, {selected.length} selecionados. Confira as sugestões:
        conciliar liga a linha a algo que já existe, sem criar outro lançamento.
      </p>
      {assistant.data?.enabled && (pending.length > 0 || suggest.isPending) && (
        <div className="card ai-bar">
          <button
            type="button"
            disabled={suggest.isPending}
            onClick={() => {
              setAiNote('')
              suggest.mutate(pending)
            }}
          >
            <Sparkles size={16} aria-hidden="true" />
            {suggest.isPending ? 'Sugerindo categorias…' : 'Sugerir categorias com IA'}
          </button>
          <p className="muted">
            Envia ao Gemini, do Google, só a descrição, o tipo e o valor{' '}
            {pending.length === 1 ? 'da linha' : `das ${pending.length} linhas`} sem categoria, e os
            nomes das suas categorias. Categorias novas só são criadas quando você confirmar a
            importação.
          </p>
        </div>
      )}
      <FormError message={suggest.error ? errorText(suggest.error) : ''} />
      {aiNote && (
        <p role="status" className="muted">
          {aiNote}
        </p>
      )}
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
                    {!row.action && <option value="">Escolha…</option>}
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
                    {!(isCard && row.type === 'income') && (
                      <option value="create">
                        Criar {row.type === 'income' ? 'receita' : 'despesa'}
                      </option>
                    )}
                    {row.refunds.map((r) => (
                      <option key={r.id} value={`refund:${r.id}`}>
                        Estorno de “{r.description}” ({plainDate(r.date)}, {money(r.amount)})
                      </option>
                    ))}
                    {/* No cartão só entra dinheiro de outra conta (pagamento). */}
                    {(!isCard || row.type === 'income') &&
                      others.map((a) => (
                        <option key={a.id} value={`transfer:${a.id}`}>
                          {isCard
                            ? `Pagamento feito por ${a.name}`
                            : `Transferência ${row.type === 'income' ? 'de' : 'para'} ${a.name}`}
                        </option>
                      ))}
                  </select>
                </td>
                <td>
                  <CategoryPicker
                    label={`Categoria de ${row.description}`}
                    type={row.type}
                    value={row.action === 'create' ? row.category : ''}
                    categories={categories.data ?? []}
                    extraNames={newNames(rows, row.type)}
                    byAi={row.byAi && row.action === 'create'}
                    disabled={!row.selected || row.action !== 'create'}
                    onChange={(category) => update(index, { category, byAi: false })}
                  />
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
      {undecided && <p className="muted">Escolha o que fazer com as linhas marcadas.</p>}
      <FormError message={change.error ? errorText(change.error) : ''} />
      <button
        type="button"
        className="primary"
        disabled={!selected.length || undecided || change.isPending}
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
  const [invert, setInvert] = useState(false)
  const [invoiceMonth, setInvoiceMonth] = useState('')
  // CSV com colunas não reconhecidas: o usuário as indica.
  const [columns, setColumns] = useState<string[]>([])
  const [mapping, setMapping] = useState({ date: '', amount: '', description: '' })
  const [preview, setPreview] = useState<{ account: number; lines: StatementLine[] } | null>(null)
  const [result, setResult] = useState<Result | null>(null)

  // Trocar conta ou arquivo descarta a prévia: ela vale só para o par lido.
  const reset = () => {
    setPreview(null)
    setResult(null)
    read.reset()
  }

  const isCard = accounts.data?.find((a) => String(a.id) === account)?.type === 'credit_card'

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!account || !file) return
    reset()
    const data = new FormData()
    data.append('account', account)
    data.append('file', file)
    if (invert) data.append('invert', 'true')
    if (isCard && invoiceMonth) data.append('invoice_month', invoiceMonth)
    for (const [field, column] of Object.entries(mapping)) {
      if (column) data.append(`${field}_column`, column)
    }
    read.mutate(
      { method: 'post', url: '/imports/preview/', data },
      {
        onSuccess: (response: { lines: StatementLine[] }) =>
          setPreview({ account: Number(account), lines: response.lines }),
        onError: (error) => {
          if (axios.isAxiosError(error) && error.response?.data?.columns) {
            setColumns(error.response.data.columns)
          }
        },
      },
    )
  }

  if (accounts.isPending) return <Loading />
  if (accounts.isError) return <LoadError onRetry={() => accounts.refetch()} />

  const forgetColumns = () => {
    setColumns([])
    setMapping({ date: '', amount: '', description: '' })
  }

  return (
    <>
      <header className="page-header">
        <h1>Importar extrato</h1>
        <Link className="button" to="/movimentacoes">
          Voltar às movimentações
        </Link>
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
              .filter((a) => a.is_active)
              .map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                  {a.type === 'credit_card' && ' (cartão)'}
                </option>
              ))}
          </select>
        </Field>
        <Field label="Arquivo OFX ou CSV">
          <input
            type="file"
            accept=".ofx,.csv"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null)
              forgetColumns()
              reset()
            }}
          />
        </Field>
        {isCard && (
          <Field label="Fatura do arquivo (opcional)">
            <input
              type="month"
              value={invoiceMonth}
              onChange={(e) => {
                setInvoiceMonth(e.target.value)
                reset()
              }}
            />
          </Field>
        )}
        <label className="check">
          <input
            type="checkbox"
            checked={invert}
            onChange={(e) => {
              setInvert(e.target.checked)
              reset()
            }}
          />{' '}
          Inverter sinais (quando despesas aparecem como entradas)
        </label>
        {columns.length > 0 &&
          (
            [
              ['date', 'Coluna da data'],
              ['amount', 'Coluna do valor'],
              ['description', 'Coluna da descrição'],
            ] as const
          ).map(([field, label]) => (
            <Field key={field} label={label}>
              <select
                value={mapping[field]}
                onChange={(e) => {
                  setMapping({ ...mapping, [field]: e.target.value })
                  reset()
                }}
              >
                <option value="">Selecione…</option>
                {columns.map((column) => (
                  <option key={column} value={column}>
                    {column}
                  </option>
                ))}
              </select>
            </Field>
          ))}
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
          isCard={isCard}
          invoiceMonth={isCard ? invoiceMonth : ''}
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
