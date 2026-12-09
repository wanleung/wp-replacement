import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import Layout from './Layout'

describe('portal navigation', () => {
  it('links to site settings', () => {
    render(
      <MemoryRouter>
        <Layout><p>Page content</p></Layout>
      </MemoryRouter>,
    )
    expect(screen.getByRole('link', { name: 'Site Settings' })).toHaveAttribute('href', '/site-settings')
  })
})
