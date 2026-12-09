import { useState } from 'react'
import { z } from 'zod'
import { parseApiError } from '../api/client'
import { useCategories, useChange } from '../api/hooks'
import { CATEGORY_TYPES, type Category } from '../api/types'
import { Empty, Field, FormError, Loading, LoadError, Modal } from '../components/ui'
import { useApiForm } from '../components/useApiForm'

const schema = z.object({
  name: z.string().trim().min(1, 'Informe o nome.').max(80),
  type: z.enum(['income', 'expense']),
  color: z.string(),
  is_active: z.boolean(),
})

function CategoryForm({
  category,
  onDone,
}: {
  category?: Category
  onDone: () => void
}) {
  const change = useChange(onDone)
  const form = useApiForm(schema, {
    name: category?.name ?? '',
    type: category?.type ?? 'expense',
    color: category?.color ?? '#64748b',
    is_active: category?.is_active ?? true,
  })
  const { errors, isSubmitting } = form.formState

  return (
    <form
      noValidate
      onSubmit={form.submit((data) =>
        change.mutateAsync(
          category
            ? { method: 'patch', url: `/categories/${category.id}/`, data }
            : { method: 'post', url: '/categories/', data },
        ),
      )}
    >
      <Field label="Nome" error={errors.name?.message}>
        <input {...form.register('name')} />
      </Field>
      <Field label="Tipo" error={errors.type?.message}>
        <select {...form.register('type')}>
          {Object.entries(CATEGORY_TYPES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Cor" error={errors.color?.message}>
        <input type="color" {...form.register('color')} />
      </Field>
      <label className="check">
        <input type="checkbox" {...form.register('is_active')} /> Categoria ativa
      </label>
      <FormError message={form.formError} />
      <button className="primary" disabled={isSubmitting}>
        Salvar
      </button>
    </form>
  )
}

export function CategoriesPage() {
  const categories = useCategories()
  const remove = useChange()
  const [editing, setEditing] = useState<Category | 'new' | null>(null)
  const close = () => setEditing(null)

  return (
    <>
      <header className="page-header">
        <h1>Categorias</h1>
        <button type="button" className="primary" onClick={() => setEditing('new')}>
          Nova categoria
        </button>
      </header>
      <FormError message={remove.error ? parseApiError(remove.error).message : ''} />

      {categories.isPending ? (
        <Loading />
      ) : categories.isError ? (
        <LoadError onRetry={() => categories.refetch()} />
      ) : !categories.data.length ? (
        <Empty>Crie categorias para organizar receitas e despesas.</Empty>
      ) : (
        <div className="grid">
          {Object.entries(CATEGORY_TYPES).map(([type, label]) => (
            <section key={type} className="card">
              <h2>{label}s</h2>
              <ul className="rows">
                {categories.data
                  .filter((c) => c.type === type)
                  .map((category) => (
                    <li key={category.id} className={category.is_active ? '' : 'inactive'}>
                      <span className="dot" style={{ background: category.color }} />
                      <span className="grow">
                        {category.name}
                        {!category.is_active && ' (inativa)'}
                      </span>
                      <button type="button" onClick={() => setEditing(category)}>
                        Editar
                      </button>
                      <button
                        type="button"
                        className="danger"
                        onClick={() => {
                          if (window.confirm(`Excluir "${category.name}"?`)) {
                            remove.mutate({
                              method: 'delete',
                              url: `/categories/${category.id}/`,
                            })
                          }
                        }}
                      >
                        Excluir
                      </button>
                    </li>
                  ))}
              </ul>
            </section>
          ))}
        </div>
      )}

      {editing && (
        <Modal
          title={editing === 'new' ? 'Nova categoria' : 'Editar categoria'}
          onClose={close}
        >
          <CategoryForm
            category={editing === 'new' ? undefined : editing}
            onDone={close}
          />
        </Modal>
      )}
    </>
  )
}
