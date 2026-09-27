import apiClient from './client'
import type { MarkdownPreview } from '@/types/markdown'
export const markdownApi = {
  preview: async (source: string, signal?: AbortSignal): Promise<MarkdownPreview> => {
    const { data } = await apiClient.post('/markdown/preview', { markdown_source: source }, { signal })
    return data
  },
}
