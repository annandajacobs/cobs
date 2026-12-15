import type { Category } from '../api/types'
import { NEW, type CategoryType } from '../lib/categories'

/** Seletor de categoria que também oferece categorias novas e marca as sugeridas pela IA. */
export function CategoryPicker({
  label,
  type,
  value,
  categories,
  extraNames,
  byAi,
  disabled,
  onChange,
}: {
  label: string
  type: CategoryType
  value: string
  categories: Category[]
  extraNames: string[]
  byAi: boolean
  disabled?: boolean
  onChange: (value: string) => void
}) {
  return (
    <div className="category-cell">
      <select
        aria-label={label}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">Sem categoria</option>
        {categories
          .filter((c) => c.type === type && c.is_active)
          .map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        {extraNames.length > 0 && (
          <optgroup label="Novas, criadas ao confirmar">
            {extraNames.map((name) => (
              <option key={name} value={NEW + name}>
                {name} (nova)
              </option>
            ))}
          </optgroup>
        )}
      </select>
      {byAi && (
        <span className="badge ai" title="Sugerida pela IA">
          IA
        </span>
      )}
    </div>
  )
}
