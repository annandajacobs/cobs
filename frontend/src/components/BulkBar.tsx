import { Trash2, X } from 'lucide-react'

export interface BulkResult {
  deleted: number
  failed: { id: number; description: string; reason: string }[]
  not_found: number
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

/** Seleção da página e exclusão das movimentações marcadas. */
export function BulkBar({
  selectable,
  selected,
  busy,
  onToggleAll,
  onClear,
  onDelete,
}: {
  selectable: number
  selected: number
  busy: boolean
  onToggleAll: () => void
  onClear: () => void
  onDelete: () => void
}) {
  if (!selectable) return null
  const all = selected === selectable
  return (
    <div className="bulk-bar">
      <label className="check">
        <input
          type="checkbox"
          checked={all}
          ref={(el) => {
            if (el) el.indeterminate = selected > 0 && !all
          }}
          onChange={onToggleAll}
        />
        Selecionar todas desta página
      </label>
      {selected > 0 && (
        <div className="actions">
          <span className="muted">{plural(selected, 'selecionada', 'selecionadas')}</span>
          <button type="button" className="danger" disabled={busy} onClick={onDelete}>
            <Trash2 size={16} aria-hidden="true" /> Excluir selecionadas
          </button>
          <button type="button" disabled={busy} onClick={onClear}>
            Limpar seleção
          </button>
        </div>
      )}
    </div>
  )
}

export function BulkResultNotice({ result, onClose }: { result: BulkResult; onClose: () => void }) {
  return (
    <section className="card notice" role="status">
      <div className="row">
        <strong>
          {plural(result.deleted, 'movimentação excluída', 'movimentações excluídas')}.
        </strong>
        <button type="button" className="icon" aria-label="Fechar aviso" onClick={onClose}>
          <X size={16} />
        </button>
      </div>
      {!!result.failed.length && (
        <>
          <p>
            {plural(result.failed.length, 'não pôde ser excluída', 'não puderam ser excluídas')}:
          </p>
          <ul className="rows">
            {result.failed.map((item) => (
              <li key={item.id}>
                <span className="grow">
                  <strong>{item.description}</strong>: {item.reason}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      {result.not_found > 0 && (
        <p className="muted">
          {plural(result.not_found, 'já tinha sido excluída', 'já tinham sido excluídas')}.
        </p>
      )}
    </section>
  )
}
