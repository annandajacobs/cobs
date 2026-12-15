import type {
  Account,
  Budget,
  ByCategory,
  Category,
  Goal,
  InstallmentPurchase,
  Invoice,
  MonthPoint,
  Recurrence,
  Summary,
  Transaction,
} from '../api/types'
import { page } from './api'
import { USER } from './render'

export const accounts: Account[] = [
  {
    id: 1,
    name: 'Corrente',
    type: 'checking',
    institution: 'Banco A',
    initial_balance: '1000.00',
    current_balance: '4079.65',
    projected_balance: '3999.65',
    reserved_balance: '0.00',
    available_balance: '4079.65',
    credit_limit: null,
    closing_day: null,
    due_day: null,
    used_limit: null,
    available_limit: null,
    is_active: true,
  },
  {
    id: 2,
    name: 'Reserva',
    type: 'savings',
    institution: '',
    initial_balance: '0.00',
    current_balance: '500.00',
    projected_balance: '500.00',
    reserved_balance: '1250.00',
    available_balance: '-750.00',
    credit_limit: null,
    closing_day: null,
    due_day: null,
    used_limit: null,
    available_limit: null,
    is_active: true,
  },
  {
    id: 3,
    name: 'Antiga',
    type: 'cash',
    institution: '',
    initial_balance: '0.00',
    current_balance: '0.00',
    projected_balance: '0.00',
    reserved_balance: '0.00',
    available_balance: '0.00',
    credit_limit: null,
    closing_day: null,
    due_day: null,
    used_limit: null,
    available_limit: null,
    is_active: false,
  },
]

/** Cartão fora da lista padrão de contas, para os testes que o usam. */
export const visa: Account = {
  id: 4,
  name: 'Visa',
  type: 'credit_card',
  institution: 'Banco A',
  initial_balance: '0.00',
  current_balance: '-450.00',
  projected_balance: '-450.00',
  reserved_balance: '0.00',
  available_balance: '-450.00',
  credit_limit: '1000.00',
  closing_day: 25,
  due_day: 5,
  used_limit: '450.00',
  available_limit: '550.00',
  is_active: true,
}

export const invoices: Invoice[] = [
  {
    month: '2026-04',
    closing_date: '2026-04-25',
    due_date: '2026-05-05',
    total: '200.00',
    paid_amount: '0.00',
    remaining: '200.00',
    charges_count: 1,
    status: 'open',
  },
  {
    month: '2026-03',
    closing_date: '2026-03-25',
    due_date: '2026-04-05',
    total: '250.00',
    paid_amount: '0.00',
    remaining: '250.00',
    charges_count: 2,
    status: 'overdue',
  },
  {
    month: '2026-02',
    closing_date: '2026-02-25',
    due_date: '2026-03-05',
    total: '120.00',
    paid_amount: '120.00',
    remaining: '0.00',
    charges_count: 1,
    status: 'paid',
  },
]

export const categories: Category[] = [
  {
    id: 10,
    name: 'Salário',
    type: 'income',
    color: '#00aa00',
    is_active: true,
  },
  {
    id: 20,
    name: 'Mercado',
    type: 'expense',
    color: '#ff0000',
    is_active: true,
  },
  {
    id: 30,
    name: 'Viagem',
    type: 'expense',
    color: '#0000ff',
    is_active: false,
  },
]

export const transactions: Transaction[] = [
  {
    id: 100,
    account: 1,
    account_name: 'Corrente',
    destination_account: null,
    destination_account_name: null,
    category: 20,
    category_name: 'Mercado',
    type: 'expense',
    description: 'Compras do mês',
    amount: '420.35',
    transaction_date: '2026-03-10T15:00:00Z',
    status: 'paid',
  },
  {
    id: 101,
    account: 1,
    account_name: 'Corrente',
    destination_account: 2,
    destination_account_name: 'Reserva',
    category: null,
    category_name: null,
    type: 'transfer',
    description: 'Guardar',
    amount: '500.00',
    transaction_date: '2026-03-11T15:00:00Z',
    status: 'pending',
  },
]

export const summary: Summary = {
  month: '2026-03',
  total_balance: '4579.65',
  projected_balance: '4499.65',
  reserved_for_goals: '0.00',
  available_balance: '4579.65',
  income: '3500.00',
  expense: '420.35',
  net: '3079.65',
  pending_income: '0.00',
  pending_expense: '80.00',
  previous: {
    income: '3000.00',
    expense: '512.00',
    net: '2488.00',
    pending_income: '0.00',
    pending_expense: '0.00',
  },
}

export const byCategory: ByCategory = {
  total: '420.35',
  categories: [
    {
      category_id: 20,
      name: 'Mercado',
      color: '#ff0000',
      total: '320.35',
      percentage: 76.2,
    },
    {
      category_id: null,
      name: 'Sem categoria',
      color: '#94a3b8',
      total: '100.00',
      percentage: 23.8,
    },
  ],
}

export const monthly: MonthPoint[] = ['10', '11', '12', '01', '02', '03'].map((m, i) => ({
  month: `${i < 3 ? 2025 : 2026}-${m}`,
  income: i === 5 ? '3500.00' : '0.00',
  expense: i === 5 ? '420.35' : '0.00',
  net: i === 5 ? '3079.65' : '0.00',
}))

export const budgets: Budget[] = [
  {
    id: 1,
    category: null,
    category_name: null,
    category_color: null,
    month: '2026-03',
    amount: '2000.00',
    spent: '420.35',
    committed: '80.00',
    available: '1579.65',
    percentage: 21,
    projected_percentage: 25,
    level: 'ok',
    projected_level: 'ok',
  },
  {
    id: 2,
    category: 20,
    category_name: 'Mercado',
    category_color: '#ff0000',
    month: '2026-03',
    amount: '300.00',
    spent: '320.35',
    committed: '0.00',
    available: '-20.35',
    percentage: 106.8,
    projected_percentage: 106.8,
    level: 'exceeded',
    projected_level: 'exceeded',
  },
]

export const goals: Goal[] = [
  {
    id: 7,
    name: 'Viagem',
    account: 2,
    account_name: 'Reserva',
    account_shortfall: null,
    target_amount: '5000.00',
    target_date: '2026-12-31',
    status: 'active',
    accumulated: '1250.00',
    remaining: '3750.00',
    progress: 25,
    monthly_needed: '375.00',
    is_overdue: false,
  },
]

export const recurrences: Recurrence[] = [
  {
    id: 5,
    account: 1,
    account_name: 'Corrente',
    destination_account: null,
    destination_account_name: null,
    category: 20,
    category_name: 'Mercado',
    type: 'expense',
    description: 'Feira semanal',
    amount: '120.00',
    frequency: 'weekly',
    start_date: '2026-03-02',
    end_date: null,
    next_occurrence: '2026-04-20',
    status: 'active',
    occurrence_count: 7,
  },
]

export const purchases: InstallmentPurchase[] = [
  {
    id: 9,
    account: 1,
    account_name: 'Corrente',
    category: 20,
    category_name: 'Mercado',
    description: 'Geladeira',
    total_amount: '1000.00',
    installment_count: 3,
    installment_amount: '333.33',
    first_due_date: '2026-02-10',
    paid_count: 1,
    pending_count: 2,
    cancelled_count: 0,
    paid_amount: '333.34',
    pending_amount: '666.66',
    next_due_date: '2026-03-10T15:00:00Z',
  },
]

/** Rotas de um usuário autenticado com dados em todas as telas. */
export function loggedInRoutes() {
  return {
    'GET /auth/me/': { data: USER },
    'GET /accounts/': { data: accounts },
    'GET /categories/': { data: categories },
    'GET /transactions/': { data: page(transactions) },
    'GET /dashboard/summary/': { data: summary },
    'GET /dashboard/by-category/': { data: byCategory },
    'GET /dashboard/monthly/': { data: monthly },
    'GET /budgets/': { data: budgets },
    'GET /goals/': { data: goals },
    'GET /recurrences/': { data: recurrences },
    'GET /installments/': { data: page(purchases) },
    'POST /recurrences/generate/': { data: { created: 0, failed: [] } },
    'GET /assistant/': { data: { enabled: false } },
  }
}
