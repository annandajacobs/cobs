import { useState } from 'react'
import { useWatch } from 'react-hook-form'
import { z } from 'zod'
import { parseApiError } from '../api/client'
import { useAccounts, useApiQuery, useCategories, useChange } from '../api/hooks'
import {
  FREQUENCIES,
  RECURRENCE_STATUSES,
  TRANSACTION_TYPES,
  type Page,
  type Recurrence,
  type Transaction,
} from '../api/types'
import { TransactionTable } from '../components/TransactionTable'
import { Empty, Field, FormError, Loading, LoadError, Modal } from '../components/ui'
import { useApiForm } from '../components/useApiForm'
import { dateInput, money, MONEY_PATTERN, plainDate } from '../lib/format'

const schema = z
  .object({
    type: z.enum(['expense', 'income', 'transfer']),
    description: z.string().trim().min(1, 'Informe a descrição.').max(200),
    amount: z
      .string()
      .regex(MONEY_PATTERN, 'Informe um valor válido.')
      .refine((v) => Number(v) > 0, 'O valor deve ser maior que zero.'),
    account: z.string().min(1, 'Selecione a conta.'),
    destination_account: z.string(),
    category: z.string(),
    frequency: z.enum(['daily', 'weekly', 'monthly', 'yearly']),
    start_date: z.string().min(1, 'Informe a data inicial.'),
    end_date: z.string(),
  })
  .refine((v) => v.type !== 'transfer' || v.destination_account !== '', {
    path: ['destination_account'],
    message: 'Selecione a conta de destino.',
  })
  .refine((v) => !v.end_date || v.end_date >= v.start_date, {
    path: ['end_date'],
    message: 'A data final deve ser igual ou posterior à inicial.',
  })

function RecurrenceForm({ rule, onDone }: { rule?: Recurrence; onDone: () => void }) {
  const accounts = useAccounts()
  const categories = useCategories()
  const change = useChange(onDone)
  const form = useApiForm(schema, {
    type: rule?.type ?? 'expense',
    description: rule?.description ?? '',
    amount: rule?.amount ?? '',
    account: String(rule?.account ?? ''),
    destination_account: String(rule?.destination_account ?? ''),
    category: String(rule?.category ?? ''),
    frequency: rule?.frequency ?? 'monthly',
    start_date: rule?.start_date ?? dateInput(new Date()),
    end_date: rule?.end_date ?? '',
  })
  const { errors, isSubmitting } = form.formState
  const type = useWatch({ control: form.control, name: 'type' })

  if (accounts.isPending || categories.isPending) return <Loading />

  const accountOptions = (current?: number | null) =>
    (accounts.data ?? [])
      .filter((a) => a.is_active || a.id === current)
      .map((a) => (
        <option key={a.id} value={a.id}>
          {a.name}
        </option>
      ))

  const submit = form.submit(({ frequency, start_date, ...values }) => {
    const isTransfer = values.type === 'transfer'
    const data = {
      ...values,
      account: Number(values.account),
      destination_account: isTransfer ? Number(values.destination_account) : null,
      category: isTransfer || !values.category ? null : Number(values.category),
      end_date: values.end_date || null,
    }
    return change.mutateAsync(
      rule
        ? { method: 'patch', url: `/recurrences/${rule.id}/`, data }
        : { method: 'post', url: '/recurrences/', data: { ...data, frequency, start_date } },
    )
  })

  return (
    <form noValidate onSubmit={submit}>
      <Field label="Tipo" error={errors.type?.message}>
        <select {...form.register('type', { onChange: () => form.setValue('category', '') })}>
          {Object.entries(TRANSACTION_TYPES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Descrição" error={errors.description?.message}>
        <input {...form.register('description')} />
      </Field>
      <Field label="Valor (R$)" error={errors.amount?.message}>
        <input type="number" step="0.01" min="0.01" {...form.register('amount')} />
      </Field>
      <Field
        label={type === 'transfer' ? 'Conta de origem' : 'Conta'}
        error={errors.account?.message}
      >
        <select {...form.register('account')}>
          <option value="">Selecione…</option>
          {accountOptions(rule?.account)}
        </select>
      </Field>
      {type === 'transfer' ? (
        <Field label="Conta de destino" error={errors.destination_account?.message}>
          <select {...form.register('destination_account')}>
            <option value="">Selecione…</option>
            {accountOptions(rule?.destination_account)}
          </select>
        </Field>
      ) : (
        <Field label="Categoria" error={errors.category?.message}>
          <select {...form.register('category')}>
            <option value="">Sem categoria</option>
            {(categories.data ?? [])
              .filter((c) => c.type === type && (c.is_active || c.id === rule?.category))
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
          </select>
        </Field>
      )}
      {rule ? (
        <p className="muted">
          {FREQUENCIES[rule.frequency]}, desde {plainDate(rule.start_date)}. Para mudar a
          frequência ou o início, crie uma nova recorrência.
        </p>
      ) : (
        <>
          <Field label="Frequência" error={errors.frequency?.message}>
            <select {...form.register('frequency')}>
              {Object.entries(FREQUENCIES).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Data inicial" error={errors.start_date?.message}>
            <input type="date" {...form.register('start_date')} />
          </Field>
        </>
      )}
      <Field label="Data final (opcional)" error={errors.end_date?.message}>
        <input type="date" {...form.register('end_date')} />
      </Field>
      <p className="muted">
        {rule
          ? 'As alterações valem para as próximas ocorrências; as já lançadas não mudam.'
          : 'Os lançamentos são criados como pendentes. Confirme cada um quando o pagamento acontecer.'}
      </p>
      <FormError message={form.formError} />
      <button className="primary" disabled={isSubmitting}>
        Salvar
      </button>
    </form>
  )
}

function Occurrences({ rule }: { rule: Recurrence }) {
  const list = useApiQuery<Page<Transaction>>('/transactions/', {
    recurrence: rule.id,
    ordering: '-transaction_date',
    page_size: 100,
  })
  if (list.isPending) return <Loading />
  if (list.isError) return <LoadError onRetry={() => list.refetch()} />
  if (!list.data.results.length) return <Empty>Nenhuma ocorrência lançada.</Empty>
  return <TransactionTable transactions={list.data.results} />
}

export function RecurrencesPage() {
  const rules = useApiQuery<Recurrence[]>('/recurrences/')
  const change = useChange()
  const [editing, setEditing] = useState<Recurrence | 'new' | null>(null)
  const [viewing, setViewing] = useState<Recurrence | null>(null)
  const close = () => setEditing(null)

  const action = (rule: Recurrence, name: 'pause' | 'resume') =>
    change.mutate({ method: 'post', url: `/recurrences/${rule.id}/${name}/` })

  return (
    <>
      <header className="page-header">
        <h1>Recorrências</h1>
        <button type="button" className="primary" onClick={() => setEditing('new')}>
          Nova recorrência
        </button>
      </header>
      <FormError message={change.error ? parseApiError(change.error).message : ''} />

      {rules.isPending ? (
        <Loading />
      ) : rules.isError ? (
        <LoadError onRetry={() => rules.refetch()} />
      ) : !rules.data.length ? (
        <Empty>Cadastre contas fixas, salários e assinaturas que se repetem.</Empty>
      ) : (
        <section className="card">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Descrição</th>
                  <th>Frequência</th>
                  <th>Próxima</th>
                  <th>Situação</th>
                  <th className="number">Valor</th>
                  <th aria-label="Ações" />
                </tr>
              </thead>
              <tbody>
                {rules.data.map((rule) => (
                  <tr key={rule.id}>
                    <td>
                      {rule.description}
                      <div className="muted">
                        {TRANSACTION_TYPES[rule.type]} · {rule.account_name}
                        {rule.destination_account_name && ` → ${rule.destination_account_name}`}
                        {rule.category_name && ` · ${rule.category_name}`}
                      </div>
                    </td>
                    <td>{FREQUENCIES[rule.frequency]}</td>
                    <td>{rule.status === 'active' ? plainDate(rule.next_occurrence) : '—'}</td>
                    <td>{RECURRENCE_STATUSES[rule.status]}</td>
                    <td className={`number ${rule.type}`}>{money(rule.amount)}</td>
                    <td>
                      <div className="actions">
                        <button type="button" onClick={() => setViewing(rule)}>
                          Ocorrências ({rule.occurrence_count})
                        </button>
                        {rule.status === 'active' && (
                          <button type="button" onClick={() => action(rule, 'pause')}>
                            Pausar
                          </button>
                        )}
                        {rule.status === 'paused' && (
                          <button type="button" onClick={() => action(rule, 'resume')}>
                            Retomar
                          </button>
                        )}
                        <button type="button" onClick={() => setEditing(rule)}>
                          Editar
                        </button>
                        <button
                          type="button"
                          className="danger"
                          onClick={() => {
                            if (
                              window.confirm(
                                `Excluir "${rule.description}"? Os lançamentos futuros pendentes serão removidos.`,
                              )
                            ) {
                              change.mutate({
                                method: 'delete',
                                url: `/recurrences/${rule.id}/`,
                              })
                            }
                          }}
                        >
                          Excluir
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {editing && (
        <Modal
          title={editing === 'new' ? 'Nova recorrência' : 'Editar recorrência'}
          onClose={close}
        >
          <RecurrenceForm rule={editing === 'new' ? undefined : editing} onDone={close} />
        </Modal>
      )}
      {viewing && (
        <Modal title={`Ocorrências: ${viewing.description}`} onClose={() => setViewing(null)} wide>
          <Occurrences rule={viewing} />
        </Modal>
      )}
    </>
  )
}
