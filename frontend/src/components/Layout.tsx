import {
  ArrowLeftRight,
  CreditCard,
  Layers,
  Gauge,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageCircle,
  Repeat,
  Tags,
  Target,
  User,
  Wallet,
  X,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../auth/context'
import { Loading } from './ui'

const LINKS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/movimentacoes', label: 'Movimentações', icon: ArrowLeftRight },
  { to: '/contas', label: 'Contas', icon: Wallet },
  { to: '/cartoes', label: 'Cartões', icon: CreditCard },
  { to: '/categorias', label: 'Categorias', icon: Tags },
  { to: '/orcamentos', label: 'Orçamentos', icon: Gauge },
  { to: '/metas', label: 'Metas', icon: Target },
  { to: '/recorrencias', label: 'Recorrências', icon: Repeat },
  { to: '/parcelamentos', label: 'Parcelamentos', icon: Layers },
  { to: '/assistente', label: 'Assistente', icon: MessageCircle },
  { to: '/perfil', label: 'Perfil', icon: User },
]

/**
 * Lança as ocorrências recorrentes que venceram desde o último acesso.
 *
 * As páginas só carregam depois disso, para que saldos e orçamentos já
 * incluam os novos lançamentos. A geração é idempotente no backend e uma
 * falha não impede o uso do app.
 */
function useRecurrenceSync() {
  const [done, setDone] = useState(false)
  useEffect(() => {
    api
      .post('/recurrences/generate/')
      .catch(() => undefined)
      .finally(() => setDone(true))
  }, [])
  return done
}

export function Layout() {
  const { signOut } = useAuth()
  const synced = useRecurrenceSync()
  // No celular o menu fica recolhido; escolher uma tela o fecha.
  const [open, setOpen] = useState(false)
  const close = () => setOpen(false)
  return (
    <div className="shell">
      <nav aria-label="Principal" className={open ? 'open' : undefined}>
        <div className="nav-top">
          <strong className="brand">COBS</strong>
          <button
            type="button"
            className="icon menu-toggle"
            aria-expanded={open}
            aria-controls="nav-links"
            aria-label={open ? 'Fechar menu' : 'Abrir menu'}
            onClick={() => setOpen(!open)}
          >
            {open ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
        <div id="nav-links" className="nav-links">
          {LINKS.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === '/'} onClick={close}>
              <Icon size={18} aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
          <button type="button" onClick={() => signOut()}>
            <LogOut size={18} aria-hidden="true" />
            <span>Sair</span>
          </button>
        </div>
      </nav>
      <main>{synced ? <Outlet /> : <Loading />}</main>
    </div>
  )
}
