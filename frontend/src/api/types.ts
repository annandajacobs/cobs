// Valores monetários chegam como string decimal para não perder precisão.

export interface User {
  id: number
  email: string
  first_name: string
  last_name: string
}

export const ACCOUNT_TYPES = {
  checking: 'Conta corrente',
  savings: 'Poupança',
  cash: 'Dinheiro físico',
  digital: 'Carteira digital',
} as const

export const CATEGORY_TYPES = { income: 'Receita', expense: 'Despesa' } as const

export const TRANSACTION_TYPES = {
  expense: 'Despesa',
  income: 'Receita',
  transfer: 'Transferência',
} as const

export const STATUSES = { paid: 'Realizada', pending: 'Pendente' } as const

export interface Account {
  id: number
  name: string
  type: keyof typeof ACCOUNT_TYPES
  institution: string
  initial_balance: string
  current_balance: string
  projected_balance: string
  is_active: boolean
}

export interface Category {
  id: number
  name: string
  type: keyof typeof CATEGORY_TYPES
  color: string
  is_active: boolean
}

export interface Transaction {
  id: number
  account: number
  account_name: string
  destination_account: number | null
  destination_account_name: string | null
  category: number | null
  category_name: string | null
  type: keyof typeof TRANSACTION_TYPES
  description: string
  amount: string
  transaction_date: string
  status: keyof typeof STATUSES
}

export interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface Totals {
  income: string
  expense: string
  net: string
  pending_income: string
  pending_expense: string
}

export interface Summary extends Totals {
  month: string
  total_balance: string
  projected_balance: string
  previous: Totals
}

export interface ByCategory {
  total: string
  categories: {
    category_id: number | null
    name: string
    color: string
    total: string
    percentage: number
  }[]
}

export interface MonthPoint {
  month: string
  income: string
  expense: string
  net: string
}
