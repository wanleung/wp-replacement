export async function readMarkdownFile(file: File): Promise<{ title: string | null; body: string }> {
  if (!/\.(md|markdown)$/i.test(file.name)) throw new Error('Choose a .md or .markdown file')
  if (file.size > 1_048_576) throw new Error('Markdown files must be 1 MiB or smaller')
  const source = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()).replace(/^\uFEFF/, '').replace(/\r\n/g, '\n')
  if (source.includes('\0')) throw new Error('Markdown cannot contain NUL characters')
  const match = (source + '\n').match(/^#\s+(.+?)(?:\s+#+)?\s*\n/)
  return match ? { title: match[1].trim(), body: source.slice(match[0].length).replace(/^\n+/, '') } : { title: null, body: source }
}
