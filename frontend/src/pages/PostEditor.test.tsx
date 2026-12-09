import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import PostEditor from './PostEditor'
import { postsApi } from '@/api/posts'
import { markdownApi } from '@/api/markdown'
import type { Post } from '@/types'
vi.mock('@/api/posts',()=>({postsApi:{get:vi.fn(),update:vi.fn(),create:vi.fn()}}))
vi.mock('@/api/taxonomy',()=>({taxonomyApi:{listCategories:async()=>({items:[]}),listTags:async()=>({items:[]})}}))
vi.mock('@/api/media',()=>({mediaApi:{list:async()=>({items:[]})}}))
vi.mock('@/api/markdown',()=>({markdownApi:{preview:vi.fn(async()=>({html:'<table><tbody><tr><td>Saved cell</td></tr></tbody></table>',heading_ids:[]}))}}))
const post={ID:42,post_title:'Title',post_content:'<table><tr><td>Saved cell</td></tr></table>',markdown_source:'| Saved cell |',content_format:'markdown',post_excerpt:'',post_name:'title',post_status:'draft',categories:[],tags:[],featured_image_id:null,featured_image_url:null} as unknown as Post
function mount() {
 const router=createMemoryRouter([{path:'/posts/:id/edit',element:<PostEditor/>},{path:'/posts',element:<p>Post list</p>}],{initialEntries:['/posts/42/edit']})
 render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><RouterProvider router={router}/></QueryClientProvider>)
 return router
}
describe('Post editor Markdown actions',()=>{
 beforeEach(()=>{vi.clearAllMocks();vi.mocked(postsApi.get).mockResolvedValue(post);vi.mocked(postsApi.update).mockResolvedValue(post)})
 it('reopens Markdown and publishes with source, not client HTML',async()=>{
  mount();expect(await screen.findByRole('textbox',{name:'Markdown source'})).toHaveValue('| Saved cell |')
  expect(document.querySelector('.tiptap')).toBeNull()
  fireEvent.click(screen.getByRole('button',{name:'Publish'}))
  await waitFor(()=>expect(postsApi.update).toHaveBeenCalled())
  const payload=vi.mocked(postsApi.update).mock.calls[0][1]
  expect(payload.post_status).toBe('publish');expect(payload.markdown_source).toBe('| Saved cell |');expect(payload.post_content).toBeUndefined()
 })
 it('Save Draft does not publish and a canceled conversion preserves source',async()=>{
  vi.spyOn(window,'confirm').mockReturnValue(false)
  mount();await screen.findByRole('textbox',{name:'Markdown source'})
  fireEvent.change(screen.getByLabelText('Editor format'),{target:{value:'html'}})
  expect(screen.getByRole('textbox',{name:'Markdown source'})).toHaveValue('| Saved cell |')
  fireEvent.click(screen.getByRole('button',{name:'Save Draft'}))
  await waitFor(()=>expect(postsApi.update).toHaveBeenCalled())
  expect(vi.mocked(postsApi.update).mock.calls[0][1].post_status).toBe('draft')
 })
 it.each([['publish','Update'],['private','Save Private']])('preserves %s status on primary save',async(status,label)=>{
  vi.mocked(postsApi.get).mockResolvedValue({...post,post_status:status} as Post)
  mount();await screen.findByRole('textbox',{name:'Markdown source'})
  fireEvent.click(screen.getByRole('button',{name:label}))
  await waitFor(()=>expect(postsApi.update).toHaveBeenCalled())
  expect(vi.mocked(postsApi.update).mock.calls[0][1].post_status).toBe(status)
 })
 it('protects future posts from an accidental publish',async()=>{
  vi.mocked(postsApi.get).mockResolvedValue({...post,post_status:'future'})
  mount();await screen.findByRole('textbox',{name:'Markdown source'})
  expect(screen.getByRole('button',{name:'Scheduled (unsupported)'})).toBeDisabled()
 })
 it('canceling navigation preserves unsaved source',async()=>{
  const confirm=vi.spyOn(window,'confirm').mockReturnValue(false)
  mount();const source=await screen.findByRole('textbox',{name:'Markdown source'})
  fireEvent.change(source,{target:{value:'unsaved'}});fireEvent.click(screen.getByRole('button',{name:'Back'}))
  await waitFor(()=>expect(confirm).toHaveBeenCalled())
  expect(source).toHaveValue('unsaved');expect(screen.queryByText('Post list')).toBeNull()
 })
})

it('shows the WordPress local publication date and submits an edited value',async()=>{
 vi.clearAllMocks()
 const datedPost={...post,post_date:'2026-09-28T10:53:00'} as Post
 vi.mocked(postsApi.get).mockResolvedValue(datedPost)
 vi.mocked(postsApi.update).mockResolvedValue(datedPost)
 mount()
 const date=await screen.findByLabelText('Publish date and time')
 expect(date).toHaveValue('2026-09-28T10:53')
 fireEvent.change(date,{target:{value:'2026-10-01T09:30'}})
 fireEvent.click(screen.getByRole('button',{name:'Save Draft'}))
 await waitFor(()=>expect(postsApi.update).toHaveBeenCalled())
 expect(vi.mocked(postsApi.update).mock.calls[0][1].post_date).toBe('2026-10-01T09:30')
})

it('does not send an unchanged imported publication date',async()=>{
 vi.clearAllMocks()
 const datedPost={...post,post_date:'2026-09-28T10:53:00'} as Post
 vi.mocked(postsApi.get).mockResolvedValue(datedPost)
 vi.mocked(postsApi.update).mockResolvedValue(datedPost)
 mount()
 expect(await screen.findByLabelText('Publish date and time')).toHaveValue('2026-09-28T10:53')
 fireEvent.click(screen.getByRole('button',{name:'Save Draft'}))
 await waitFor(()=>expect(postsApi.update).toHaveBeenCalled())
 expect(vi.mocked(postsApi.update).mock.calls[0][1]).not.toHaveProperty('post_date')
})

it('a successful new-post save navigates without asking to discard saved work',async()=>{
 const confirm=vi.spyOn(window,'confirm').mockReturnValue(false)
 vi.mocked(postsApi.create).mockResolvedValue(post)
 const router=createMemoryRouter([{path:'/posts/new',element:<PostEditor/>},{path:'/posts/:id/edit',element:<p>Saved editor</p>}],{initialEntries:['/posts/new']})
 render(<QueryClientProvider client={new QueryClient()}><RouterProvider router={router}/></QueryClientProvider>)
 fireEvent.change(screen.getByPlaceholderText('Add title'),{target:{value:'New title'}})
 fireEvent.click(screen.getByRole('button',{name:'Publish'}))
 expect(await screen.findByText('Saved editor')).toBeInTheDocument()
 expect(confirm).not.toHaveBeenCalled()
})

it('freezes content and file replacement while conversion is pending',async()=>{
 vi.mocked(postsApi.get).mockResolvedValue(post)
 vi.spyOn(window,'confirm').mockReturnValue(true)
 let finish!: (result: {html:string;heading_ids:string[]})=>void
 vi.mocked(markdownApi.preview).mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve}))
 mount();await screen.findByRole('textbox',{name:'Markdown source'})
 fireEvent.change(screen.getByLabelText('Editor format'),{target:{value:'html'}})
 expect(screen.getByRole('textbox',{name:'Markdown source'})).toBeDisabled()
 expect(screen.getByLabelText('Import Markdown file')).toBeDisabled()
 expect(screen.getByRole('button',{name:'Save Draft'})).toBeDisabled()
 finish({html:'<p>Converted</p>',heading_ids:[]})
 await waitFor(()=>expect(screen.queryByRole('textbox',{name:'Markdown source'})).toBeNull())
})
it('freezes edits during a save and reopens the submitted content',async()=>{
 vi.mocked(postsApi.get).mockResolvedValue(post)
 let finish!: (result:Post)=>void
 vi.mocked(postsApi.update).mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve}))
 mount();await screen.findByRole('textbox',{name:'Markdown source'})
 fireEvent.change(screen.getByRole('textbox',{name:'Markdown source'}),{target:{value:'Submitted'}})
 fireEvent.click(screen.getByRole('button',{name:'Save Draft'}))
 await waitFor(()=>expect(screen.getByRole('textbox',{name:'Markdown source'})).toBeDisabled())
 expect(screen.getByPlaceholderText('Add title')).toBeDisabled()
 expect(screen.getByLabelText('Import Markdown file')).toBeDisabled()
 finish({...post,markdown_source:'Submitted',post_content:'<p>Submitted</p>'})
 await waitFor(()=>expect(screen.getByRole('textbox',{name:'Markdown source'})).toBeEnabled())
 expect(screen.getByRole('textbox',{name:'Markdown source'})).toHaveValue('Submitted')
})
