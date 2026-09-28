import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { markdownApi } from '@/api/markdown'
import { taxonomyApi } from '@/api/taxonomy'
import { readMarkdownFile } from '@/lib/markdownFile'
import { useUnsavedChanges } from '@/lib/useUnsavedChanges'
import type { ImportItem, ImportPreview, ImportRequest, ImportResult } from '@/types/markdown'
import type { Term } from '@/types'

export default function MarkdownImport() {
  const [namespace, setNamespace] = useState(localStorage.getItem('markdownCollection') || '')
  const [siteUrl, setSiteUrl] = useState(localStorage.getItem('markdownSite') || '')
  const [permalink, setPermalink] = useState(localStorage.getItem('markdownPermalink') || '/%postname%/')
  const [mapping, setMapping] = useState('{}')
  const [items, setItems] = useState<ImportItem[]>([])
  const [categories, setCategories] = useState<Term[]>([])
  const [tags, setTags] = useState<Term[]>([])
  const [categoryIds, setCategoryIds] = useState<number[]>([])
  const [tagIds, setTagIds] = useState<number[]>([])
  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const [previewRequest, setPreviewRequest] = useState<ImportRequest | null>(null)
  const [result, setResult] = useState<ImportResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useUnsavedChanges(items.length > 0 && !result)
  useEffect(() => {
    taxonomyApi.listCategories().then(data => setCategories(data.items)).catch(() => {})
    taxonomyApi.listTags().then(data => setTags(data.items)).catch(() => {})
  }, [])
  useEffect(() => {
    setPreview(null); setPreviewRequest(null); setResult(null)
    localStorage.setItem('markdownCollection', namespace)
    localStorage.setItem('markdownSite', siteUrl)
    localStorage.setItem('markdownPermalink', permalink)
  }, [namespace, siteUrl, permalink, mapping, items, categoryIds, tagIds])

  const readFiles = async (files: FileList | null) => {
    if (!files) return
    setBusy(true); setError(''); setPreview(null); setPreviewRequest(null); setResult(null)
    try {
      const selected = Array.from(files)
      if (!selected.length || selected.length > 100 || selected.reduce((sum, file) => sum + file.size, 0) > 10 * 1_048_576) throw new Error('Select 1–100 files, no more than 10 MiB total')
      if (new Set(selected.map(f => f.name)).size !== selected.length) throw new Error('Filenames must be unique in a collection')
      const imported = await Promise.all(selected.map(async file => {
        const document = await readMarkdownFile(file)
        return { filename: file.name, markdown_source: document.title ? `# ${document.title}\n\n${document.body}` : document.body, title: document.title || file.name.replace(/\.(md|markdown)$/i, '') }
      }))
      setItems(imported)
    } catch (e) { setError(e instanceof Error ? e.message : 'Cannot read files') }
    finally { setBusy(false) }
  }
  const reportError = (e: unknown) => {
    const detail = (e as {response?: {data?: {detail?: unknown}}})?.response?.data?.detail
    setError(typeof detail === 'string' ? detail : Array.isArray(detail) ? detail.map((item: {msg?: string}) => item.msg || 'Invalid input').join('; ') : e instanceof Error ? e.message : 'Import failed. Review the inputs and try preview again.')
  }
  const previewBatch = async () => {
    setBusy(true); setError(''); setPreview(null); setResult(null)
    try {
      const request: ImportRequest = {namespace, site:{base_url:siteUrl,permalink_structure:permalink},
        items:items.map(item => ({...item, category_ids:categoryIds,tag_ids:tagIds})), published_targets:JSON.parse(mapping)}
      const data = await markdownApi.previewImport(request)
      setPreviewRequest(request); setPreview(data)
    } catch (e) { reportError(e) }
    finally { setBusy(false) }
  }
  const apply = async () => {
    if (!preview || !previewRequest) return
    setBusy(true); setError('')
    try { setResult(await markdownApi.applyImport(previewRequest, preview.preview_hash)); setPreview(null) }
    catch (e) { reportError(e); setPreview(null) }
    finally { setBusy(false) }
  }
  const updateItem = (index: number, key: 'title' | 'slug' | 'excerpt', value: string) => setItems(items.map((item, i) => i === index ? {...item,[key]:key === 'slug' && !value ? undefined : value} : item))
  return <div className="max-w-5xl mx-auto space-y-5">
    <h1 className="text-2xl font-bold">Import Markdown drafts</h1>
    <p>Preview a collection, then import it as drafts. Use the same collection name to reimport files. Manual edits and published posts are protected.</p>
    <fieldset disabled={busy} className="card p-4 space-y-4">
      <label className="block">Collection name<input className="input" value={namespace} onChange={e => setNamespace(e.target.value)} placeholder="my-articles" /></label>
      <label className="block">Site URL<input className="input" value={siteUrl} onChange={e => setSiteUrl(e.target.value)} placeholder="https://example.com" /></label>
      <label className="block">Permalink pattern<input className="input" value={permalink} onChange={e => setPermalink(e.target.value)} /></label>
      <p className="text-sm text-gray-500">Use your site's post-ID or post-name pattern, such as /blog/archives/%post_id% or /%postname%/.</p>
      <label className="block">Markdown files<input className="input" type="file" multiple accept=".md,.markdown" onChange={e => void readFiles(e.target.files)} /></label>
      <div className="grid grid-cols-2 gap-4">
        <label>Categories<select multiple className="input" value={categoryIds.map(String)} onChange={e => setCategoryIds(Array.from(e.target.selectedOptions, option => Number(option.value)))}>{categories.map(t => <option key={t.term_taxonomy_id} value={t.term_taxonomy_id}>{t.name}</option>)}</select></label>
        <label>Tags<select multiple className="input" value={tagIds.map(String)} onChange={e => setTagIds(Array.from(e.target.selectedOptions, option => Number(option.value)))}>{tags.map(t => <option key={t.term_taxonomy_id} value={t.term_taxonomy_id}>{t.name}</option>)}</select></label>
      </div>
      <details><summary>Links to already published articles</summary>
        <p className="text-sm my-2">Map source filenames to published post IDs, for example: {'{"introduction.md": 123}'}.</p>
        <label>Published article mapping<textarea className="input font-mono" value={mapping} onChange={e => setMapping(e.target.value)} /></label>
      </details>
      {items.map((item,index) => <div key={item.filename} className="border-t pt-3 space-y-2">
        <p className="font-medium">{item.filename}</p>
        <label className="block">Title for {item.filename}<input className="input" value={item.title || ''} onChange={e => updateItem(index,'title',e.target.value)} /></label>
        <label className="block">Slug for {item.filename}<input className="input" placeholder="Generated from title" value={item.slug || ''} onChange={e => updateItem(index,'slug',e.target.value)} /></label>
        <label className="block">Excerpt for {item.filename}<textarea className="input" value={item.excerpt || ''} onChange={e => updateItem(index,'excerpt',e.target.value)} /></label>
      </div>)}
      <button className="btn-secondary" disabled={busy || !items.length || !namespace || !siteUrl} onClick={() => void previewBatch()}>Preview import</button>
    </fieldset>
    {error && <p role="alert" className="text-red-600">{error}</p>}
    {preview && <div className="card p-4 overflow-x-auto"><table className="w-full"><thead><tr><th>File</th><th>Title / slug</th><th>Action</th><th>Review</th></tr></thead><tbody>
      {preview.items.map(item => <tr key={item.filename}><td>{item.filename}</td><td>{item.title}<br/><code>{item.slug}</code></td><td>{item.action}</td><td>{[...item.errors,...item.warnings].map((message,i) => <p key={i}>{message}</p>)}</td></tr>)}
    </tbody></table></div>}
    <button className="btn-primary" disabled={busy || !preview || preview.items.some(item => item.action === 'conflict')} onClick={() => void apply()}>Import drafts</button>
    {busy && <p role="status">Working…</p>}
    {result && <div className="card p-4"><h2 className="font-bold">Draft import complete</h2><ul>{result.items.map(item => <li key={item.post_id}><Link className="text-blue-600 underline" to={item.editor_path}>Edit {item.filename}</Link> — {item.action}{item.draft_dependencies.length > 0 && <p>Links to unpublished drafts: {item.draft_dependencies.join(', ')}</p>}</li>)}</ul></div>}
  </div>
}
