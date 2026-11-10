import { useEffect } from 'react'
import { useEditor, EditorContent } from '@tiptap/react'
import { mergeAttributes, Node } from '@tiptap/core'
import type { DOMOutputSpec } from '@tiptap/pm/model'
import StarterKit from '@tiptap/starter-kit'
import Image from '@tiptap/extension-image'
import Link from '@tiptap/extension-link'
import Placeholder from '@tiptap/extension-placeholder'
import Underline from '@tiptap/extension-underline'
import TextAlign from '@tiptap/extension-text-align'
import {
  Bold, Italic, UnderlineIcon, Strikethrough,
  List, ListOrdered, Quote, Undo, Redo,
  Link as LinkIcon, Image as ImageIcon, ImagePlus,
  AlignLeft, AlignCenter, AlignRight,
  Heading1, Heading2, Heading3, Code,
} from 'lucide-react'

// Images are block nodes, and Link is an inline mark — a mark cannot attach to a
// block node, so the Link extension can never produce <a><img></a>. Giving the
// image its own href attribute sidesteps the mark system entirely: renderHTML
// emits the wrapping anchor, and parseHTML reads it back off the parent element.
const LinkableImage = Image.extend({
  addAttributes() {
    return {
      ...this.parent?.(),
      href: {
        default: null,
        parseHTML: (element) =>
          element.parentElement?.closest('a')?.getAttribute('href') ?? null,
        // Emitted by renderHTML as the anchor, never as an attribute on <img>.
        renderHTML: () => ({}),
      },
    }
  },

  renderHTML({ node, HTMLAttributes }): DOMOutputSpec {
    const img: DOMOutputSpec = [
      'img',
      mergeAttributes(this.options.HTMLAttributes, HTMLAttributes),
    ]
    const href = node.attrs.href as string | null
    return href ? ['a', { href, rel: 'noopener noreferrer' }, img] : img
  },
})

// A captioned image: <figure>[<a>]<img>[</a>]<figcaption>…</figcaption></figure>.
// The caption is real inline content, so it is edited by typing into it; the
// image, alt text and link live in attributes and are edited via the toolbar.
const Figure = Node.create({
  name: 'figure',
  group: 'block',
  content: 'inline*',
  draggable: true,
  isolating: true,

  addAttributes() {
    return {
      src: { default: null },
      alt: { default: null },
      href: { default: null },
    }
  },

  parseHTML() {
    return [
      {
        tag: 'figure',
        // Only the caption is editable content; the image comes from attributes.
        contentElement: (element) =>
          (element as HTMLElement).querySelector('figcaption') ??
          document.createElement('figcaption'),
        getAttrs: (element) => {
          const img = (element as HTMLElement).querySelector('img')
          if (!img) return false // not our kind of figure; let other rules try
          return {
            src: img.getAttribute('src'),
            alt: img.getAttribute('alt'),
            href: img.parentElement?.closest('a')?.getAttribute('href') ?? null,
          }
        },
      },
    ]
  },

  renderHTML({ node }) {
    const { src, alt, href } = node.attrs as Record<string, string | null>
    const img: DOMOutputSpec = ['img', { src, ...(alt ? { alt } : {}) }]
    const media: DOMOutputSpec = href
      ? ['a', { href, rel: 'noopener noreferrer' }, img]
      : img
    return ['figure', {}, media, ['figcaption', 0]]
  },
})

interface ToolbarButtonProps {
  onClick: () => void
  active?: boolean
  title: string
  children: React.ReactNode
  disabled?: boolean
}

function ToolbarButton({ onClick, active, title, children, disabled }: ToolbarButtonProps) {
  return (
    <button
      type="button"
      title={title}
      disabled={disabled}
      onClick={onClick}
      className={`p-1.5 rounded transition-colors disabled:opacity-40 ${
        active
          ? 'bg-blue-100 text-blue-700'
          : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'
      }`}
    >
      {children}
    </button>
  )
}

interface RichEditorProps {
  content: string
  onChange: (html: string) => void
  placeholder?: string
}

export default function RichEditor({ content, onChange, placeholder = 'Start writing...' }: RichEditorProps) {
  const editor = useEditor({
    extensions: [
      StarterKit,
      Underline,
      LinkableImage.configure({ inline: false }),
      Figure,
      Link.configure({ openOnClick: false }),
      Placeholder.configure({ placeholder }),
      TextAlign.configure({ types: ['heading', 'paragraph'] }),
    ],
    content,
    onUpdate: ({ editor }) => {
      onChange(editor.getHTML())
    },
  })

  // Sync content into editor when it changes externally (e.g. loaded from API)
  useEffect(() => {
    if (!editor) return
    const current = editor.getHTML()
    if (content !== current) {
      editor.commands.setContent(content, false)
    }
  }, [content, editor])

  if (!editor) return null

  const addLink = () => {
    const url = window.prompt('Enter URL:')
    if (url) {
      editor.chain().focus().setLink({ href: url }).run()
    }
  }

  // Also used to edit the image under the cursor, so alt text and the link can be
  // changed after insertion rather than only at the moment it is added.
  const addImage = () => {
    const editing = editor.isActive('image')
    const current = editing ? editor.getAttributes('image') : {}

    const src = window.prompt('Image URL:', current.src ?? '')
    if (src === null) return
    if (!src.trim()) return

    const alt = window.prompt(
      'Alt text (describes the image for screen readers — leave blank if decorative):',
      current.alt ?? '',
    )
    if (alt === null) return

    const href = window.prompt(
      'Link the image to (optional — leave blank for no link):',
      current.href ?? '',
    )
    if (href === null) return

    const attrs = {
      src: src.trim(),
      alt: alt.trim() || null,
      href: href.trim() || null,
    }

    if (editing) {
      editor.chain().focus().updateAttributes('image', attrs).run()
    } else {
      editor.chain().focus().insertContent({ type: 'image', attrs }).run()
    }
  }

  // Captioned image. On an existing figure this edits the image/alt/link only —
  // the caption is ordinary text, so it is edited by typing into it directly.
  const addFigure = () => {
    const editing = editor.isActive('figure')
    const current = editing ? editor.getAttributes('figure') : {}

    const src = window.prompt('Image URL:', current.src ?? '')
    if (src === null) return
    if (!src.trim()) return

    const alt = window.prompt(
      'Alt text (describes the image for screen readers):',
      current.alt ?? '',
    )
    if (alt === null) return

    const href = window.prompt(
      'Link the image to (optional — leave blank for no link):',
      current.href ?? '',
    )
    if (href === null) return

    const attrs = {
      src: src.trim(),
      alt: alt.trim() || null,
      href: href.trim() || null,
    }

    if (editing) {
      editor.chain().focus().updateAttributes('figure', attrs).run()
      return
    }

    const caption = window.prompt('Caption (shown below the image):', '')
    if (caption === null) return
    editor.chain().focus().insertContent({
      type: 'figure',
      attrs,
      content: caption.trim() ? [{ type: 'text', text: caption.trim() }] : [],
    }).run()
  }

  return (
    <div className="border border-gray-300 rounded-lg overflow-hidden focus-within:ring-2 focus-within:ring-blue-500 focus-within:border-transparent">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-0.5 border-b border-gray-200 bg-gray-50 px-2 py-1.5">
        <ToolbarButton title="Bold" onClick={() => editor.chain().focus().toggleBold().run()} active={editor.isActive('bold')}>
          <Bold size={15} />
        </ToolbarButton>
        <ToolbarButton title="Italic" onClick={() => editor.chain().focus().toggleItalic().run()} active={editor.isActive('italic')}>
          <Italic size={15} />
        </ToolbarButton>
        <ToolbarButton title="Underline" onClick={() => editor.chain().focus().toggleUnderline().run()} active={editor.isActive('underline')}>
          <UnderlineIcon size={15} />
        </ToolbarButton>
        <ToolbarButton title="Strikethrough" onClick={() => editor.chain().focus().toggleStrike().run()} active={editor.isActive('strike')}>
          <Strikethrough size={15} />
        </ToolbarButton>

        <div className="w-px h-5 bg-gray-300 mx-1" />

        <ToolbarButton title="H1" onClick={() => editor.chain().focus().toggleHeading({ level: 1 }).run()} active={editor.isActive('heading', { level: 1 })}>
          <Heading1 size={15} />
        </ToolbarButton>
        <ToolbarButton title="H2" onClick={() => editor.chain().focus().toggleHeading({ level: 2 }).run()} active={editor.isActive('heading', { level: 2 })}>
          <Heading2 size={15} />
        </ToolbarButton>
        <ToolbarButton title="H3" onClick={() => editor.chain().focus().toggleHeading({ level: 3 }).run()} active={editor.isActive('heading', { level: 3 })}>
          <Heading3 size={15} />
        </ToolbarButton>

        <div className="w-px h-5 bg-gray-300 mx-1" />

        <ToolbarButton title="Bullet list" onClick={() => editor.chain().focus().toggleBulletList().run()} active={editor.isActive('bulletList')}>
          <List size={15} />
        </ToolbarButton>
        <ToolbarButton title="Ordered list" onClick={() => editor.chain().focus().toggleOrderedList().run()} active={editor.isActive('orderedList')}>
          <ListOrdered size={15} />
        </ToolbarButton>
        <ToolbarButton title="Blockquote" onClick={() => editor.chain().focus().toggleBlockquote().run()} active={editor.isActive('blockquote')}>
          <Quote size={15} />
        </ToolbarButton>
        <ToolbarButton title="Code" onClick={() => editor.chain().focus().toggleCode().run()} active={editor.isActive('code')}>
          <Code size={15} />
        </ToolbarButton>

        <div className="w-px h-5 bg-gray-300 mx-1" />

        <ToolbarButton title="Align left" onClick={() => editor.chain().focus().setTextAlign('left').run()} active={editor.isActive({ textAlign: 'left' })}>
          <AlignLeft size={15} />
        </ToolbarButton>
        <ToolbarButton title="Align center" onClick={() => editor.chain().focus().setTextAlign('center').run()} active={editor.isActive({ textAlign: 'center' })}>
          <AlignCenter size={15} />
        </ToolbarButton>
        <ToolbarButton title="Align right" onClick={() => editor.chain().focus().setTextAlign('right').run()} active={editor.isActive({ textAlign: 'right' })}>
          <AlignRight size={15} />
        </ToolbarButton>

        <div className="w-px h-5 bg-gray-300 mx-1" />

        <ToolbarButton title="Insert link" onClick={addLink} active={editor.isActive('link')}>
          <LinkIcon size={15} />
        </ToolbarButton>
        <ToolbarButton
          title={editor.isActive('image') ? 'Edit image (URL, alt text, link)' : 'Insert image'}
          onClick={addImage}
          active={editor.isActive('image')}
        >
          <ImageIcon size={15} />
        </ToolbarButton>
        <ToolbarButton
          title={
            editor.isActive('figure')
              ? 'Edit figure image (URL, alt text, link)'
              : 'Insert image with caption'
          }
          onClick={addFigure}
          active={editor.isActive('figure')}
        >
          <ImagePlus size={15} />
        </ToolbarButton>

        <div className="w-px h-5 bg-gray-300 mx-1" />

        <ToolbarButton title="Undo" onClick={() => editor.chain().focus().undo().run()} disabled={!editor.can().undo()}>
          <Undo size={15} />
        </ToolbarButton>
        <ToolbarButton title="Redo" onClick={() => editor.chain().focus().redo().run()} disabled={!editor.can().redo()}>
          <Redo size={15} />
        </ToolbarButton>
      </div>

      {/* Editor */}
      <EditorContent editor={editor} className="bg-white" />
    </div>
  )
}
