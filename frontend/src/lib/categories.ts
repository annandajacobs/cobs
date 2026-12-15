/** Escolha de categoria: existente (id) ou nova (`new:<nome>`), como nas telas de revisão. */

/** Prefixo das categorias novas, que só são criadas quando o usuário confirma. */
export const NEW = 'new:'

export type CategoryType = 'income' | 'expense'

/** Sugestão de categoria devolvida pela IA. */
export interface Suggestion {
  category: number | null
  new_category: string | null
}

/** Valor do seletor para uma sugestão: id, `new:<nome>` ou vazio. */
export const suggestionValue = ({ category, new_category }: Suggestion) =>
  category ? String(category) : new_category ? NEW + new_category : ''

/** Nomes novos já escolhidos para o tipo, para serem oferecidos em todas as linhas. */
export function newNames(values: { type: CategoryType; category: string }[], type: CategoryType) {
  return [
    ...new Set(
      values
        .filter((v) => v.type === type && v.category.startsWith(NEW))
        .map((v) => v.category.slice(NEW.length)),
    ),
  ]
}

/** O que a API espera: categoria existente ou nome de uma nova. */
export function categoryPayload(value: string) {
  return value.startsWith(NEW)
    ? { category: null, new_category: value.slice(NEW.length) }
    : { category: value ? Number(value) : null }
}
