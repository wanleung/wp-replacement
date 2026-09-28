import { describe, it, expect } from 'vitest'
import { readMarkdownFile } from './markdownFile'
function file(name: string, text: string) {
 const bytes=new TextEncoder().encode(text)
 return {name,size:bytes.length,arrayBuffer:async()=>bytes.buffer} as File
}
describe('Markdown file import',()=>{
 it('extracts only an initial H1 and keeps Unicode',async()=>{
  expect(await readMarkdownFile(file('post.md','# 中文\n\nBody'))).toEqual({title:'中文',body:'Body'})
  expect((await readMarkdownFile(file('post.md','```\n# code\n```'))).title).toBeNull()
 })
 it('rejects bad encodings, extensions, NUL, and byte overflow',async()=>{
  await expect(readMarkdownFile(file('post.txt','x'))).rejects.toThrow()
  await expect(readMarkdownFile(file('post.md','密'.repeat(349526)))).rejects.toThrow()
  await expect(readMarkdownFile(file('post.md','\0'))).rejects.toThrow()
  await expect(readMarkdownFile({name:'bad.md',size:1,arrayBuffer:async()=>new Uint8Array([255]).buffer} as File)).rejects.toThrow()
 })
})
