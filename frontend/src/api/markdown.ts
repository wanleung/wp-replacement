import apiClient from './client'
import type { MarkdownPreview, ImportRequest, ImportPreview, ImportResult } from '@/types/markdown'
export const markdownApi = {
  previewImport: async (request: ImportRequest): Promise<ImportPreview> => {
    return (await apiClient.post('/markdown/import/preview', request)).data
  },
  applyImport: async (request: ImportRequest, preview_hash: string): Promise<ImportResult> => {
    return (await apiClient.post('/markdown/import/apply', { request, preview_hash })).data
  },
  preview: async (source: string, signal?: AbortSignal): Promise<MarkdownPreview> => {
    const { data } = await apiClient.post('/markdown/preview', { markdown_source: source }, { signal })
    return data
  },
}
