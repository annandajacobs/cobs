const currency = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })
const compact = new Intl.NumberFormat('pt-BR', {
  notation: 'compact',
  maximumFractionDigits: 1,
})

export const money = (value: string | number) => currency.format(Number(value))
export const compactNumber = (value: number) => compact.format(value)
export const shortDate = (iso: string) => new Date(iso).toLocaleDateString('pt-BR')

/** Data pura AAAA-MM-DD (sem horário), exibida sem conversão de fuso. */
export const plainDate = (day: string) => day.split('-').reverse().join('/')

const pad = (n: number) => String(n).padStart(2, '0')

/** AAAA-MM-DD no fuso do navegador. */
export const dateInput = (date: Date) =>
  `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`

export const currentMonth = () => dateInput(new Date()).slice(0, 7)

/** Primeiro e último dia de um mês AAAA-MM. */
export function monthRange(month: string) {
  const [year, m] = month.split('-').map(Number)
  return { date_from: `${month}-01`, date_to: dateInput(new Date(year, m, 0)) }
}

export function monthLabel(month: string) {
  const [year, m] = month.split('-').map(Number)
  return new Date(year, m - 1, 1)
    .toLocaleDateString('pt-BR', { month: 'short', year: '2-digit' })
    .replace('.', '')
    .replace(' de ', '/')
}

/** Valor monetário positivo com até duas casas decimais. */
export const MONEY_PATTERN = /^\d{1,12}(\.\d{1,2})?$/

/** Divide um total em parcelas de centavos inteiros, como o backend. */
export function splitAmount(total: number, parts: number) {
  const cents = Math.round(total * 100)
  const base = Math.floor(cents / parts)
  const rest = cents - base * parts
  return Array.from({ length: parts }, (_, i) => (base + (i < rest ? 1 : 0)) / 100)
}
