import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { mockApi } from './api'
import { loggedInRoutes } from './fixtures'
import { renderApp } from './render'

describe('Menu principal', () => {
  it('abre e fecha pelo botão e fecha ao escolher uma tela', async () => {
    mockApi(loggedInRoutes())
    const { user } = renderApp('/')

    const toggle = await screen.findByRole('button', { name: 'Abrir menu' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await user.click(toggle)
    expect(screen.getByRole('button', { name: 'Fechar menu' })).toHaveAttribute(
      'aria-expanded',
      'true',
    )
    expect(screen.getByRole('navigation', { name: 'Principal' })).toHaveClass('open')

    await user.click(screen.getByRole('link', { name: 'Metas' }))
    expect(await screen.findByRole('heading', { name: 'Metas' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Abrir menu' })).toHaveAttribute(
      'aria-expanded',
      'false',
    )
  })
})
