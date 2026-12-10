import type {
  Account,
  ByCategory,
  Category,
  MonthPoint,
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
    is_active: false,
  },
]

export const categories: Category[] = [
  { id: 10, name: 'Salário', type: 'income', color: '#00aa00', is_active: true },
  { id: 20, name: 'Mercado', type: 'expense', color: '#ff0000', is_active: true },
  { id: 30, name: 'Viagem', type: 'expense', color: '#0000ff', is_active: false },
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
    { category_id: 20, name: 'Mercado', color: '#ff0000', total: '320.35', percentage: 76.2 },
    { category_id: null, name: 'Sem categoria', color: '#94a3b8', total: '100.00', percentage: 23.8 },
  ],
}

export const monthly: MonthPoint[] = ['10', '11', '12', '01', '02', '03'].map(
  (m, i) => ({
    month: `${i < 3 ? 2025 : 2026}-${m}`,
    income: i === 5 ? '3500.00' : '0.00',
    expense: i === 5 ? '420.35' : '0.00',
    net: i === 5 ? '3079.65' : '0.00',
  }),
)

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
  }
}
