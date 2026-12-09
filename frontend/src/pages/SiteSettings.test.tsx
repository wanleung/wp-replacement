import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import apiClient from '@/api/client'
import SiteSettings from './SiteSettings'

vi.mock('@/api/client', () => ({ default: { get: vi.fn(), put: vi.fn() } }))

const initialSettings = {
  social_links: [],
  menu_pages: [
    { id: 11, title: 'About', slug: 'about', in_menu: true },
    { id: 12, title: 'About Me', slug: 'about-me', in_menu: true },
  ],
}

function mount() {
  const router = createMemoryRouter([{ path: '/', element: <SiteSettings /> }])
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
}

describe('site settings', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(apiClient.get).mockResolvedValue({ data: initialSettings })
    vi.mocked(apiClient.put).mockResolvedValue({ data: initialSettings })
  })

  it('lets me hide the old About page and add a social link without unpublishing pages', async () => {
    mount()
    expect(await screen.findByRole('heading', { name: 'Site settings' })).toBeInTheDocument()
    const oldAbout = screen.getByRole('checkbox', { name: 'Show in menu: About' })
    const newAbout = screen.getByRole('checkbox', { name: 'Show in menu: About Me' })
    expect(oldAbout).toBeChecked()
    expect(newAbout).toBeChecked()
    fireEvent.click(oldAbout)

    fireEvent.click(screen.getByRole('button', { name: 'Add social link' }))
    fireEvent.change(screen.getByRole('combobox', { name: 'Social network 1' }), { target: { value: 'linkedin' } })
    fireEvent.change(screen.getByRole('textbox', { name: 'Profile URL 1' }), { target: { value: 'https://linkedin.com/in/example' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save site settings' }))

    await waitFor(() => expect(apiClient.put).toHaveBeenCalled())
    expect(apiClient.put).toHaveBeenCalledWith('/site-settings', {
      social_links: [{ platform: 'linkedin', label: 'LinkedIn', url: 'https://linkedin.com/in/example' }],
      menu_page_ids: [12],
    })
  })

  it('recognizes an existing label-only link and keeps it during edits', async () => {
    vi.mocked(apiClient.get).mockResolvedValue({
      data: {
        ...initialSettings,
        social_links: [{ label: 'Instagram', url: 'https://instagram.com/example' }],
      },
    })
    mount()
    expect(await screen.findByRole('combobox', { name: 'Social network 1' })).toHaveValue('instagram')
    fireEvent.change(screen.getByRole('textbox', { name: 'Profile URL 1' }), { target: { value: 'https://instagram.com/updated' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save site settings' }))
    await waitFor(() => expect(apiClient.put).toHaveBeenCalled())
    expect(apiClient.put).toHaveBeenCalledWith('/site-settings', {
      social_links: [{ platform: 'instagram', label: 'Instagram', url: 'https://instagram.com/updated' }],
      menu_page_ids: [11, 12],
    })
  })
})
