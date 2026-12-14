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
  credit_card: 'Cartão de crédito',
} as const

export const CATEGORY_TYPES = { income: 'Receita', expense: 'Despesa' } as const

export const TRANSACTION_TYPES = {
  expense: 'Despesa',
  income: 'Receita',
  transfer: 'Transferência',
} as const

export const STATUSES = {
  paid: 'Realizada',
  pending: 'Pendente',
  cancelled: 'Cancelada',
} as const

/** Todos os tipos, incluindo estornos (criados a partir de uma despesa). */
export const TYPE_LABELS = { ...TRANSACTION_TYPES, refund: 'Estorno' } as const

export interface Account {
  id: number
  name: string
  type: keyof typeof ACCOUNT_TYPES
  institution: string
  initial_balance: string
  current_balance: string
  projected_balance: string
  reserved_balance: string
  available_balance: string
  /** Apenas cartões de crédito; nulos nas demais contas. */
  credit_limit: string | null
  closing_day: number | null
  due_day: number | null
  used_limit: string | null
  available_limit: string | null
  is_active: boolean
}

export type InvoiceStatus = 'open' | 'closed' | 'overdue' | 'paid'

export interface Invoice {
  /** Mês em que a fatura fecha, AAAA-MM. */
  month: string
  closing_date: string
  due_date: string
  total: string
  paid_amount: string
  remaining: string
  charges_count: number
  status: InvoiceStatus
}

export interface InvoiceDetail extends Invoice {
  charges: Transaction[]
  payments: Transaction[]
}

export interface StatementLine {
  external_id: string
  /** AAAA-MM-DD */
  date: string
  amount: string
  type: 'income' | 'expense'
  description: string
  status: 'new' | 'imported' | 'match' | 'possible_duplicate'
  /** Nulo quando não há ação óbvia (crédito no cartão): o usuário escolhe. */
  suggested_action: 'create' | 'match' | 'transfer' | 'invoice' | 'refund' | null
  /** Compras que um crédito no cartão pode estar estornando. */
  refunds: { id: number; description: string; date: string; amount: string }[]
  /** Lançamento existente que corresponde à linha. */
  match: {
    id: number
    description: string
    date: string
    status: 'paid' | 'pending'
  } | null
  invoice: { card: number; card_name: string; month: string } | null
  suggested_category: number | null
  suggested_account: number | null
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
  type: keyof typeof TYPE_LABELS
  description: string
  amount: string
  transaction_date: string
  status: keyof typeof STATUSES
  /** Fatura do cartão (AAAA-MM-01); nula fora de cartões. */
  invoice_month?: string | null
  refund_of?: number | null
  refund_of_description?: string | null
  refunded_amount?: string | null
  recurrence?: number | null
  occurrence_date?: string | null
  installment_purchase?: number | null
  installment_number?: number | null
  installment_count?: number | null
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
  refunds?: string
  pending_income: string
  pending_expense: string
}

export interface Summary extends Totals {
  month: string
  total_balance: string
  projected_balance: string
  reserved_for_goals: string
  available_balance: string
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

export type Level = 'ok' | 'warning' | 'exceeded'

export interface Budget {
  id: number
  category: number | null
  category_name: string | null
  category_color: string | null
  month: string
  amount: string
  spent: string
  committed: string
  available: string
  percentage: number
  projected_percentage: number
  level: Level
  projected_level: Level
}

export const GOAL_STATUSES = {
  active: 'Em andamento',
  achieved: 'Concluída',
  cancelled: 'Cancelada',
} as const

export interface Goal {
  id: number
  name: string
  account: number | null
  account_name: string | null
  account_shortfall: string | null
  target_amount: string
  target_date: string | null
  status: keyof typeof GOAL_STATUSES
  accumulated: string
  remaining: string
  progress: number
  monthly_needed: string | null
  is_overdue: boolean
}

export interface Contribution {
  id: number
  amount: string
  date: string
  note: string
  transaction: number | null
  transaction_description: string | null
}

export const FREQUENCIES = {
  daily: 'Diária',
  weekly: 'Semanal',
  monthly: 'Mensal',
  yearly: 'Anual',
} as const

export const RECURRENCE_STATUSES = {
  active: 'Ativa',
  paused: 'Pausada',
  finished: 'Encerrada',
} as const

export interface Recurrence {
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
  frequency: keyof typeof FREQUENCIES
  start_date: string
  end_date: string | null
  next_occurrence: string
  status: keyof typeof RECURRENCE_STATUSES
  occurrence_count: number
}

export interface InstallmentPurchase {
  id: number
  account: number
  account_name: string
  category: number | null
  category_name: string | null
  description: string
  total_amount: string
  installment_count: number
  installment_amount: string
  first_due_date: string
  paid_count: number
  pending_count: number
  cancelled_count: number
  paid_amount: string
  pending_amount: string
  next_due_date: string | null
  installments?: Transaction[]
}
