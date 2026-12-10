import { X } from 'lucide-react'
import { useEffect, useRef, type ReactNode } from 'react'

export const Loading = () => (
  <p className="state" role="status">
    Carregando…
  </p>
)

export const LoadError = ({ onRetry }: { onRetry: () => void }) => (
  <div className="state" role="alert">
    <p>Não foi possível carregar os dados.</p>
    <button type="button" onClick={onRetry}>
      Tentar novamente
    </button>
  </div>
)

export const Empty = ({ children }: { children: ReactNode }) => (
  <p className="state">{children}</p>
)

export function Field({
  label,
  error,
  children,
}: {
  label: string
  error?: string
  children: ReactNode
}) {
  // O erro fica fora do <label> para não entrar no nome acessível do campo.
  return (
    <div className="field">
      <label>
        <span>{label}</span>
        {children}
      </label>
      {error && (
        <small className="error" role="alert">
          {error}
        </small>
      )}
    </div>
  )
}

export const FormError = ({ message }: { message?: string }) =>
  message ? (
    <p className="error" role="alert">
      {message}
    </p>
  ) : null

export function Modal({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string
  onClose: () => void
  children: ReactNode
  wide?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-label={title}
      className={wide ? 'wide' : undefined}
    >
      <header>
        <h2>{title}</h2>
        <button type="button" className="icon" onClick={onClose} aria-label="Fechar">
          <X size={18} />
        </button>
      </header>
      {children}
    </dialog>
  )
}
