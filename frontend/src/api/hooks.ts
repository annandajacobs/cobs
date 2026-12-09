import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './client'
import type { Account, Category } from './types'

export function useApiQuery<T>(url: string, params?: Record<string, unknown>) {
  return useQuery({
    queryKey: [url, params],
    queryFn: async () => (await api.get<T>(url, { params })).data,
  })
}

export const useAccounts = () => useApiQuery<Account[]>('/accounts/')
export const useCategories = () => useApiQuery<Category[]>('/categories/')

interface Change {
  method: 'post' | 'patch' | 'delete'
  url: string
  data?: unknown
}

/** Escritas afetam saldos e indicadores, então todo o cache é invalidado. */
export function useChange(onSuccess?: () => void) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (change: Change) => (await api.request(change)).data,
    onSuccess: async () => {
      await queryClient.invalidateQueries()
      onSuccess?.()
    },
  })
}
