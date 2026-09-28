export interface MarkdownPreview { html: string; heading_ids: string[] }
export interface ImportItem {
  filename: string; markdown_source: string; title?: string; excerpt?: string; slug?: string;
  category_ids?: number[]; tag_ids?: number[];
}
export interface ImportRequest {
  namespace: string; site: { base_url: string; permalink_structure: string };
  items: ImportItem[]; published_targets: Record<string, number>;
}
export interface ImportPreviewItem {
  filename: string; title: string; slug: string;
  action: 'create' | 'unchanged' | 'update-draft' | 'conflict';
  post_id: number | null; errors: string[]; warnings: string[];
}
export interface ImportPreview { items: ImportPreviewItem[]; preview_hash: string }
export interface ImportResult { items: {
  filename: string; post_id: number; action: string; editor_path: string;
  canonical_url: string; draft_dependencies: string[];
}[] }
