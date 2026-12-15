import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { api, parseApiError } from '../api/client'
import { useCategories, useChange } from '../api/hooks'
import { money, shortDate } from '../lib/format'
import { CategoryPicker } from './CategoryPicker'
import {
  categoryPayload,
  NEW,
  newNames,
  suggestionValue,
  type CategoryType,
  type Suggestion,
} from '../lib/categories'
import { Empty, FormError, Modal } from './ui'

interface Item extends Suggestion {
  id: number
  transaction_date: string
  description: string
  type: CategoryType
  amount: string
  account_name: string
}

interface Row extends Item {
  /** Id de uma categoria existente, `new:<nome>` ou vazio (não altera). */
  value: string
  byAi: boolean
}

interface Result {
  updated: number
  failed: { id: number; description: string; reason: string }[]
  not_found: number
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

/**
 * Sugere categorias para as movimentações sem categoria. Nada é gravado até o
 * usuário revisar e aplicar.
 */
export function AiCategorizeDialog({ onClose }: { onClose: () => void }) {
  const categories = useCategories()
  const apply = useChange()
  const [rows, setRows] = useState<Row[] | null>(null)
  const [total, setTotal] = useState(0)
  // Resumo do que a IA devolveu; não muda quando o usuário troca as escolhas.
  const [summary, setSummary] = useState({ suggested: 0, created: 0 })
  const [result, setResult] = useState<Result | null>(null)
  const suggest = useMutation({
    mutationFn: async () =>
      (await api.post<{ items: Item[]; total: number }>('/assistant/categorize-transactions/'))
        .data,
    onSuccess: (data) => {
      const loaded = data.items.map((item) => {
        const value = suggestionValue(item)
        return { ...item, value, byAi: Boolean(value) }
      })
      setTotal(data.total)
      setRows(loaded)
      setSummary({
        suggested: loaded.filter((row) => row.value).length,
        created: new Set(loaded.filter((r) => r.value.startsWith(NEW)).map((r) => r.value)).size,
      })
    },
  })

  const chosen = (rows ?? []).filter((row) => row.value)
  const options = (rows ?? []).map((row) => ({ type: row.type, category: row.value }))

  const update = (id: number, value: string) =>
    setRows((current) =>
      (current ?? []).map((row) => (row.id === id ? { ...row, value, byAi: false } : row)),
    )

  const save = () =>
    apply.mutate(
      {
        method: 'post',
        url: '/transactions/bulk-categorize/',
        data: {
          items: chosen.map((row) => {
            const { category, new_category } = categoryPayload(row.value)
            return new_category ? { id: row.id, new_category } : { id: row.id, category }
          }),
        },
      },
      { onSuccess: setResult },
    )

  return (
    <Modal title="Categorizar com IA" onClose={onClose} wide>
      {result ? (
        <>
          <p role="status">
            {plural(result.updated, 'movimentação categorizada', 'movimentações categorizadas')}.
          </p>
          {result.failed.length > 0 && (
            <>
              <p>
                {plural(result.failed.length, 'não pôde ser alterada', 'não puderam ser alteradas')}
                :
              </p>
              <ul>
                {result.failed.map((f) => (
                  <li key={f.id}>
                    {f.description}: {f.reason}
                  </li>
                ))}
              </ul>
            </>
          )}
          <div className="actions">
            <button type="button" className="primary" onClick={onClose}>
              Fechar
            </button>
          </div>
        </>
      ) : rows === null ? (
        <>
          <p>
            A IA sugere uma categoria para as movimentações que estão sem nenhuma, usando as suas
            categorias ou propondo novas. Você revisa tudo antes de aplicar.
          </p>
          <p className="muted">
            Envia ao Gemini, do Google, só a descrição, o tipo e o valor das movimentações sem
            categoria (até as 200 mais recentes) e os nomes das suas categorias. Datas, contas, seu
            nome e e-mail não são enviados.
          </p>
          <FormError message={suggest.error ? parseApiError(suggest.error).message : ''} />
          <div className="actions">
            <button type="button" onClick={onClose}>
              Cancelar
            </button>
            <button
              type="button"
              className="primary"
              disabled={suggest.isPending}
              onClick={() => suggest.mutate()}
            >
              {suggest.isPending ? 'Buscando sugestões…' : 'Buscar sugestões'}
            </button>
          </div>
        </>
      ) : rows.length === 0 ? (
        <>
          <Empty>Todas as suas movimentações já têm categoria.</Empty>
          <div className="actions">
            <button type="button" onClick={onClose}>
              Fechar
            </button>
          </div>
        </>
      ) : (
        <>
          <p role="status" className="muted">
            {summary.suggested === 0
              ? 'A IA não encontrou categoria para essas movimentações. Você pode escolher abaixo.'
              : `A IA sugeriu categoria para ${summary.suggested} de ${plural(
                  rows.length,
                  'movimentação',
                  'movimentações',
                )}${
                  summary.created > 0
                    ? `, com ${plural(summary.created, 'categoria nova', 'categorias novas')}`
                    : ''
                }. Confira e troque o que quiser.`}{' '}
            As que ficarem em “Sem categoria” não mudam.
            {total > rows.length &&
              ` Estas são as ${rows.length} mais recentes de ${total}: depois de aplicar, busque de novo para as demais.`}
          </p>
          <div className="table-wrap">
            <table className="ai-review">
              <thead>
                <tr>
                  <th>Descrição</th>
                  <th>Categoria</th>
                  <th className="number c-value">Valor</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td>
                      {row.description}
                      <div className="muted">
                        {shortDate(row.transaction_date)} · {row.account_name}
                        <span className="mobile-only">
                          {' '}
                          · {row.type === 'income' ? '+' : '−'}
                          {money(row.amount)}
                        </span>
                      </div>
                    </td>
                    <td>
                      <CategoryPicker
                        label={`Categoria de ${row.description}`}
                        type={row.type}
                        value={row.value}
                        categories={categories.data ?? []}
                        extraNames={newNames(options, row.type)}
                        byAi={row.byAi}
                        onChange={(value) => update(row.id, value)}
                      />
                    </td>
                    <td className={`number c-value ${row.type}`}>
                      {row.type === 'income' ? '+' : '−'}
                      {money(row.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <FormError message={apply.error ? parseApiError(apply.error).message : ''} />
          <div className="actions">
            <button type="button" onClick={onClose}>
              Cancelar
            </button>
            <button
              type="button"
              className="primary"
              disabled={!chosen.length || apply.isPending}
              onClick={save}
            >
              Aplicar {plural(chosen.length, 'categoria', 'categorias')}
            </button>
          </div>
        </>
      )}
    </Modal>
  )
}
