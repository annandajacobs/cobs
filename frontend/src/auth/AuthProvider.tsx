import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { useEffect, type ReactNode } from 'react'
import { api } from '../api/client'
import type { User } from '../api/types'
import { Loading, LoadError } from '../components/ui'
import { AuthContext, type AuthValue } from './context'

const ME = ['me']

async function fetchMe(): Promise<User | null> {
  try {
    return (await api.get<User>('/auth/me/')).data
  } catch (error) {
    if (axios.isAxiosError(error) && error.response?.status === 401) return null
    throw error
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const me = useQuery({ queryKey: ME, queryFn: fetchMe, staleTime: Infinity })

  // Dados de um usuário nunca podem sobreviver no cache após o fim da sessão.
  const forget = () => {
    queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== ME[0] })
    queryClient.setQueryData(ME, null)
  }

  useEffect(() => {
    const id = api.interceptors.response.use(undefined, (error) => {
      const url: string = error.config?.url ?? ''
      if (error.response?.status === 401 && url !== '/auth/me/') {
        queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== ME[0] })
        queryClient.setQueryData(ME, null)
      }
      return Promise.reject(error)
    })
    return () => api.interceptors.response.eject(id)
  }, [queryClient])

  const value: AuthValue = {
    user: me.data ?? null,
    signIn: async (mode, data) => {
      await api.get('/auth/csrf/')
      const { data: user } = await api.post<User>(`/auth/${mode}/`, data)
      forget()
      queryClient.setQueryData(ME, user)
    },
    signOut: async () => {
      await api.post('/auth/logout/')
      forget()
    },
  }

  if (me.isPending) return <Loading />
  if (me.isError) return <LoadError onRetry={() => me.refetch()} />
  return <AuthContext value={value}>{children}</AuthContext>
}
