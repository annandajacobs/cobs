import { useWatch } from 'react-hook-form'
import { z } from 'zod'
import { useChange } from '../api/hooks'
import { ACCOUNT_TYPES, type Account } from '../api/types'
import { MONEY_PATTERN } from '../lib/format'
import { Field, FormError } from './ui'
import { useApiForm } from './useApiForm'

const day = (message: string) =>
  z.string().refine((v) => v === '' || (/^\d+$/.test(v) && +v >= 1 && +v <= 28), message)

const schema = z
  .object({
    name: z.string().trim().min(1, 'Informe o nome.').max(100),
    type: z.enum(['checking', 'savings', 'cash', 'digital', 'credit_card']),
    institution: z.string().max(100),
    current_balance: z.string().regex(/^-?\d{1,12}(\.\d{1,2})?$/, 'Informe um valor válido.'),
    credit_limit: z.string(),
    closing_day: day('Use um dia de 1 a 28.'),
    due_day: day('Use um dia de 1 a 28.'),
    is_active: z.boolean(),
  })
  .superRefine((v, ctx) => {
    if (v.type !== 'credit_card') return
    if (!MONEY_PATTERN.test(v.credit_limit) || Number(v.credit_limit) <= 0) {
      ctx.addIssue({
        code: 'custom',
        path: ['credit_limit'],
        message: 'Informe o limite.',
      })
    }
    for (const field of ['closing_day', 'due_day'] as const) {
      if (!v[field]) {
        ctx.addIssue({
          code: 'custom',
          path: [field],
          message: 'Informe o dia (1 a 28).',
        })
      }
    }
  })

/** Contas e cartões usam o mesmo cadastro; `kind` define os campos mostrados. */
export function AccountForm({
  account,
  kind,
  onDone,
}: {
  account?: Account
  kind: 'account' | 'card'
  onDone: () => void
}) {
  const change = useChange(onDone)
  const form = useApiForm(schema, {
    name: account?.name ?? '',
    type: account?.type ?? (kind === 'card' ? 'credit_card' : 'checking'),
    institution: account?.institution ?? '',
    current_balance: account?.current_balance ?? '0.00',
    credit_limit: account?.credit_limit ?? '',
    closing_day: account?.closing_day ? String(account.closing_day) : '',
    due_day: account?.due_day ? String(account.due_day) : '',
    is_active: account?.is_active ?? true,
  })
  const { errors, isSubmitting } = form.formState
  const isCard = useWatch({ control: form.control, name: 'type' }) === 'credit_card'

  return (
    <form
      noValidate
      onSubmit={form.submit(
        ({ credit_limit, closing_day, due_day, current_balance, ...values }) => {
          // O saldo só vai quando foi informado ou mudou: o servidor ajusta a conta
          // para chegar a ele, e reenviar o mesmo valor desfaria lançamentos feitos
          // enquanto o formulário estava aberto.
          const balance =
            !account || Number(current_balance) !== Number(account.current_balance)
              ? { current_balance }
              : {}
          // Só cartões têm limite e dias; as demais contas não enviam esses campos.
          const data =
            values.type === 'credit_card'
              ? {
                  ...values,
                  credit_limit,
                  closing_day: Number(closing_day),
                  due_day: Number(due_day),
                }
              : {
                  ...values,
                  ...balance,
                  credit_limit: null,
                  closing_day: null,
                  due_day: null,
                }
          return change.mutateAsync(
            account
              ? { method: 'patch', url: `/accounts/${account.id}/`, data }
              : { method: 'post', url: '/accounts/', data },
          )
        },
      )}
    >
      <Field label="Nome" error={errors.name?.message}>
        <input {...form.register('name')} />
      </Field>
      {kind === 'account' && (
        <Field label="Tipo" error={errors.type?.message}>
          <select {...form.register('type')}>
            {Object.entries(ACCOUNT_TYPES)
              .filter(([value]) => value !== 'credit_card')
              .map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
          </select>
        </Field>
      )}
      <Field label="Instituição (opcional)" error={errors.institution?.message}>
        <input {...form.register('institution')} />
      </Field>
      {isCard ? (
        <>
          <Field label="Limite (R$)" error={errors.credit_limit?.message}>
            <input type="number" step="0.01" min="0.01" {...form.register('credit_limit')} />
          </Field>
          <Field label="Dia de fechamento" error={errors.closing_day?.message}>
            <input type="number" min="1" max="28" {...form.register('closing_day')} />
          </Field>
          <Field label="Dia de vencimento" error={errors.due_day?.message}>
            <input type="number" min="1" max="28" {...form.register('due_day')} />
          </Field>
          <p className="muted">
            Compras até o dia do fechamento entram na fatura do mês; as seguintes, na fatura do mês
            seguinte. Mudar o dia vale só para novas compras.
          </p>
        </>
      ) : (
        <>
          <Field label="Saldo atual (R$)" error={errors.current_balance?.message}>
            <input type="number" step="0.01" {...form.register('current_balance')} />
          </Field>
          {account && (
            <p className="muted">
              Já inclui as movimentações e os extratos importados. Para corrigir, informe quanto há
              hoje na conta: o saldo é ajustado sem criar movimentação, então relatórios e
              orçamentos não mudam.
            </p>
          )}
        </>
      )}
      <label className="check">
        <input type="checkbox" {...form.register('is_active')} />{' '}
        {kind === 'card' ? 'Cartão ativo' : 'Conta ativa'}
      </label>
      <FormError message={form.formError} />
      <button className="primary" disabled={isSubmitting}>
        Salvar
      </button>
    </form>
  )
}
