import { render, screen, fireEvent, waitFor, act } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import MarkdownEditor from './MarkdownEditor'
import { markdownApi } from '@/api/markdown'
vi.mock('@/api/markdown', () => ({ markdownApi: { preview: vi.fn() } }))
describe('Markdown preview', () => {
  it('shows server HTML and source without a rich-text roundtrip', async () => {
    vi.mocked(markdownApi.preview).mockResolvedValue({html:'<table><tbody><tr><td>value</td></tr></tbody></table>',heading_ids:[]})
    const change=vi.fn()
    render(<MarkdownEditor source="| value |" onChange={change} />)
    expect(screen.getByRole('textbox',{name:'Markdown source'})).toHaveValue('| value |')
    expect(await screen.findByRole('table')).toHaveTextContent('value')
    fireEvent.change(screen.getByRole('textbox'),{target:{value:'new'}})
    expect(change).toHaveBeenCalledWith('new')
  })
  it('does not let an old response replace a new preview', async () => {
    let resolveOld!: (value: {html:string;heading_ids:string[]})=>void
    vi.mocked(markdownApi.preview).mockImplementationOnce(()=>new Promise(resolve=>{resolveOld=resolve}))
      .mockResolvedValueOnce({html:'<p>Newest</p>',heading_ids:[]})
    const {rerender}=render(<MarkdownEditor source="old" onChange={()=>{}} />)
    await waitFor(()=>expect(resolveOld).toBeDefined())
    rerender(<MarkdownEditor source="new" onChange={()=>{}} />)
    expect(await screen.findByText('Newest')).toBeInTheDocument()
    await act(async()=>resolveOld({html:'<p>Stale</p>',heading_ids:[]}))
    expect(screen.queryByText('Stale')).not.toBeInTheDocument()
  })
  it('clears the preview when rendering fails', async () => {
    vi.mocked(markdownApi.preview).mockRejectedValue(new Error('failed'))
    render(<MarkdownEditor source="broken" onChange={()=>{}} />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Preview unavailable')
  })
})
