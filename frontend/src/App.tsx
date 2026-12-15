import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth/context'
import { Layout } from './components/Layout'
import { Loading } from './components/ui'
import { AccountsPage } from './pages/AccountsPage'
import { AuthPage } from './pages/AuthPage'
import { CategoriesPage } from './pages/CategoriesPage'
import { DashboardPage } from './pages/DashboardPage'
import { ProfilePage } from './pages/ProfilePage'
import { TransactionsPage } from './pages/TransactionsPage'

// Telas de planejamento são baixadas só quando abertas.
const BudgetsPage = lazy(() =>
  import('./pages/BudgetsPage').then((m) => ({ default: m.BudgetsPage })),
)
const GoalsPage = lazy(() => import('./pages/GoalsPage').then((m) => ({ default: m.GoalsPage })))
const RecurrencesPage = lazy(() =>
  import('./pages/RecurrencesPage').then((m) => ({
    default: m.RecurrencesPage,
  })),
)
const InstallmentsPage = lazy(() =>
  import('./pages/InstallmentsPage').then((m) => ({
    default: m.InstallmentsPage,
  })),
)

const InvoicesPage = lazy(() =>
  import('./pages/InvoicesPage').then((m) => ({ default: m.InvoicesPage })),
)

const ImportPage = lazy(() =>
  import('./pages/ImportPage').then((m) => ({ default: m.ImportPage })),
)

const AssistantPage = lazy(() =>
  import('./pages/AssistantPage').then((m) => ({ default: m.AssistantPage })),
)

const CardsPage = lazy(() =>
  import('./pages/CardsPage').then((m) => ({ default: m.CardsPage })),
)

const deferred = (page: ReactNode) => <Suspense fallback={<Loading />}>{page}</Suspense>

function App() {
  const { user } = useAuth()

  if (!user) {
    return (
      <Routes>
        <Route path="/entrar" element={<AuthPage key="login" mode="login" />} />
        <Route path="/cadastro" element={<AuthPage key="register" mode="register" />} />
        <Route path="*" element={<Navigate to="/entrar" replace />} />
      </Routes>
    )
  }

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<DashboardPage />} />
        <Route path="movimentacoes" element={<TransactionsPage />} />
        <Route path="movimentacoes/importar" element={deferred(<ImportPage />)} />
        <Route path="contas" element={<AccountsPage />} />
        <Route path="cartoes" element={deferred(<CardsPage />)} />
        <Route path="cartoes/:id/faturas" element={deferred(<InvoicesPage />)} />
        {/* Endereço antigo das faturas, mantido para links salvos. */}
        <Route path="contas/:id/faturas" element={deferred(<InvoicesPage />)} />
        <Route path="categorias" element={<CategoriesPage />} />
        <Route path="orcamentos" element={deferred(<BudgetsPage />)} />
        <Route path="metas" element={deferred(<GoalsPage />)} />
        <Route path="recorrencias" element={deferred(<RecurrencesPage />)} />
        <Route path="parcelamentos" element={deferred(<InstallmentsPage />)} />
        <Route path="assistente" element={deferred(<AssistantPage />)} />
        <Route path="perfil" element={<ProfilePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}

export default App
