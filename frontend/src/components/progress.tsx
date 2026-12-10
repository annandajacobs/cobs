import { CircleAlert, CircleCheck, TriangleAlert } from 'lucide-react'
import type { Level } from '../api/types'

const LEVELS = {
  ok: { label: 'Dentro do limite', icon: CircleCheck },
  warning: { label: 'Próximo do limite', icon: TriangleAlert },
  exceeded: { label: 'Limite ultrapassado', icon: CircleAlert },
} as const

/** Barra de progresso; a cor acompanha o nível e nunca é a única pista. */
export function Meter({
  label,
  value,
  level = 'ok',
}: {
  label: string
  value: number
  level?: Level
}) {
  return (
    <div
      className={`meter ${level}`}
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.min(value, 100)}
      aria-valuetext={`${value.toLocaleString('pt-BR')}%`}
    >
      <span style={{ width: `${Math.min(value, 100)}%` }} />
    </div>
  )
}

export function LevelBadge({ level }: { level: Level }) {
  const { label, icon: Icon } = LEVELS[level]
  return (
    <span className={`level ${level}`}>
      <Icon size={16} aria-hidden="true" />
      {label}
    </span>
  )
}
