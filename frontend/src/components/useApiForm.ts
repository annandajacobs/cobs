import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm, type DefaultValues, type FieldValues, type Path } from 'react-hook-form'
import type { z } from 'zod'
import { parseApiError } from '../api/client'

/** react-hook-form + zod, exibindo os erros devolvidos pela API. */
export function useApiForm<T extends FieldValues>(
  schema: z.ZodType<T, T>,
  defaultValues: DefaultValues<T>,
) {
  const form = useForm<T>({ resolver: zodResolver(schema), defaultValues })
  const [formError, setFormError] = useState('')

  const submit = (send: (values: T) => Promise<unknown>) =>
    form.handleSubmit(async (values) => {
      setFormError('')
      try {
        await send(values)
      } catch (error) {
        const { fields, message } = parseApiError(error)
        const known = Object.keys(values)
        const unplaced = [message]
        for (const [name, text] of Object.entries(fields)) {
          if (known.includes(name)) form.setError(name as Path<T>, { message: text })
          else unplaced.push(text)
        }
        setFormError(unplaced.filter(Boolean).join(' '))
      }
    })

  return { ...form, submit, formError }
}
