import { useEffect, useState } from 'react'
import { markdownApi } from '@/api/markdown'

export default function MarkdownEditor({ source, onChange }: { source: string; onChange: (source: string) => void }) {
  const [preview, setPreview] = useState('')
  const [error, setError] = useState(false)
  const [pending, setPending] = useState(true)
  useEffect(() => {
    let active = true
    const controller = new AbortController()
    setPreview(''); setError(false); setPending(true)
    const timer = window.setTimeout(() => {
      markdownApi.preview(source, controller.signal).then(result => {
        if (active) { setPreview(result.html); setPending(false) }
      }).catch(() => { if (active) { setError(true); setPending(false) } })
    }, 250)
    return () => { active = false; controller.abort(); window.clearTimeout(timer) }
  }, [source])
  return <div className="grid grid-cols-1 xl:grid-cols-2 divide-y xl:divide-y-0 xl:divide-x">
    <div className="p-4">
      <label htmlFor="markdown-source" className="label">Markdown source</label>
      <textarea id="markdown-source" className="input font-mono text-sm min-h-[28rem] resize-y" value={source} onChange={e => onChange(e.target.value)} spellCheck={false} />
    </div>
    <div className="p-4 min-w-0" aria-label="Markdown preview">
      <h3 className="label">Preview</h3>
      {pending && <p className="text-gray-500">Rendering preview…</p>}
      {error && <p role="alert" className="text-red-600">Preview unavailable. Check your connection or Markdown size.</p>}
      {!pending && !error && <div className="markdown-preview" dangerouslySetInnerHTML={{ __html: preview }} />}
    </div>
  </div>
}
