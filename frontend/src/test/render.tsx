import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import type { User } from '../api/types'
import { AuthProvider } from '../auth/AuthProvider'

export const USER: User = {
  id: 1,
  email: 'ana@example.com',
  first_name: 'Ana',
  last_name: '',
}

/** Renderiza a aplicação completa, como o navegador faria, a partir de `path`. */
export function renderApp(path = '/') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const user = userEvent.setup()
  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return { user, ...view }
}
