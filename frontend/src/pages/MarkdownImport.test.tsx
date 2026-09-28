import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { describe,it,expect,vi,beforeEach } from 'vitest'
import MarkdownImport from './MarkdownImport'
import { markdownApi } from '@/api/markdown'
vi.mock('@/api/taxonomy',()=>({taxonomyApi:{listCategories:async()=>({items:[]}),listTags:async()=>({items:[]})}}))
vi.mock('@/api/markdown',()=>({markdownApi:{previewImport:vi.fn(),applyImport:vi.fn()}}))
function mount(){render(<RouterProvider router={createMemoryRouter([{path:'/',element:<MarkdownImport/>}])}/>)}
async function selectFile(){
 const file=new File(['# Article\n\nBody'],'a.md',{type:'text/markdown'})
 Object.defineProperty(file,'arrayBuffer',{value:async()=>new TextEncoder().encode('# Article\n\nBody').buffer})
 fireEvent.change(screen.getByLabelText('Markdown files'),{target:{files:[file]}})
 await screen.findByText('a.md')
 fireEvent.change(screen.getByLabelText('Collection name'),{target:{value:'test'}})
 fireEvent.change(screen.getByLabelText('Site URL'),{target:{value:'https://example.test'}})
}
describe('Batch Markdown import',()=>{
 beforeEach(()=>{vi.clearAllMocks();localStorage.clear()})
 it('requires preview and returns editor links after importing drafts',async()=>{
  vi.mocked(markdownApi.previewImport).mockResolvedValue({preview_hash:'abc',items:[{filename:'a.md',title:'Article',slug:'article',action:'create',post_id:null,errors:[],warnings:[]}]})
  vi.mocked(markdownApi.applyImport).mockResolvedValue({items:[{filename:'a.md',post_id:42,action:'create',editor_path:'/posts/42/edit',canonical_url:'https://example.test/42',draft_dependencies:[]}]})
  mount();expect(screen.getByRole('button',{name:'Import drafts'})).toBeDisabled()
  await selectFile();fireEvent.click(screen.getByRole('button',{name:'Preview import'}))
  await waitFor(()=>expect(screen.getByRole('button',{name:'Import drafts'})).not.toBeDisabled())
  fireEvent.click(screen.getByRole('button',{name:'Import drafts'}))
  expect(await screen.findByRole('link',{name:'Edit a.md'})).toHaveAttribute('href','/posts/42/edit')
 })
 it('blocks conflicts and invalidates preview when settings change',async()=>{
  vi.mocked(markdownApi.previewImport).mockResolvedValue({preview_hash:'abc',items:[{filename:'a.md',title:'Article',slug:'article',action:'conflict',post_id:42,errors:['Manual edits'],warnings:[]}]})
  mount();await selectFile();fireEvent.click(screen.getByRole('button',{name:'Preview import'}))
  await screen.findByText('Manual edits')
  expect(screen.getByRole('button',{name:'Import drafts'})).toBeDisabled()
  fireEvent.change(screen.getByLabelText('Collection name'),{target:{value:'other'}})
  expect(screen.queryByText('Manual edits')).toBeNull()
 })
})
