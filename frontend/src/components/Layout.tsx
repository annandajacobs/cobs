import {
  ArrowLeftRight,
  LayoutDashboard,
  LogOut,
  Tags,
  User,
  Wallet,
} from 'lucide-react'
import { NavLink, Outlet } from 'react-router-dom'
import { useAuth } from '../auth/context'

const LINKS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/movimentacoes', label: 'Movimentações', icon: ArrowLeftRight },
  { to: '/contas', label: 'Contas', icon: Wallet },
  { to: '/categorias', label: 'Categorias', icon: Tags },
  { to: '/perfil', label: 'Perfil', icon: User },
]

export function Layout() {
  const { signOut } = useAuth()
  return (
    <div className="shell">
      <nav aria-label="Principal">
        <strong className="brand">COBS</strong>
        {LINKS.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === '/'}>
            <Icon size={18} aria-hidden="true" />
            <span>{label}</span>
          </NavLink>
        ))}
        <button type="button" onClick={() => signOut()}>
          <LogOut size={18} aria-hidden="true" />
          <span>Sair</span>
        </button>
      </nav>
      <main>
        <Outlet />
      </main>
    </div>
  )
}
