import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Save, Trash2 } from 'lucide-react'
import toast from 'react-hot-toast'
import apiClient from '@/api/client'
import Spinner from '@/components/Spinner'

interface SocialLink {
  platform?: string
  label: string
  url: string
}

const SOCIAL_NETWORKS = [
  ['linkedin', 'LinkedIn'], ['x', 'X'], ['instagram', 'Instagram'], ['facebook', 'Facebook'],
  ['youtube', 'YouTube'], ['github', 'GitHub'], ['patreon', 'Patreon'], ['threads', 'Threads'],
  ['tiktok', 'TikTok'], ['other', 'Other'],
] as const

const normalizePlatform = (link: SocialLink) => {
  const platform = link.platform?.toLowerCase()
  if (SOCIAL_NETWORKS.some(([value]) => value === platform)) return platform!
  const legacyLabel = link.label.trim().toLowerCase().replace(/[^a-z]/g, '')
  const aliases: Record<string, string> = { twitter: 'x', x: 'x', linkedin: 'linkedin', instagram: 'instagram', facebook: 'facebook', youtube: 'youtube', github: 'github', patreon: 'patreon', threads: 'threads', tiktok: 'tiktok' }
  return aliases[legacyLabel] ?? 'other'
}

interface MenuPage {
  id: number
  title: string
  slug: string
  in_menu: boolean
}

interface SiteSettingsData {
  social_links: SocialLink[]
  menu_pages: MenuPage[]
}

interface SiteSettingsPayload {
  social_links: SocialLink[]
  menu_page_ids: number[]
}

export default function SiteSettings() {
  const queryClient = useQueryClient()
  const [socialLinks, setSocialLinks] = useState<SocialLink[]>([])
  const [menuPageIds, setMenuPageIds] = useState<number[]>([])
  const { data, isLoading } = useQuery({
    queryKey: ['site-settings'],
    queryFn: async () => (await apiClient.get<SiteSettingsData>('/site-settings')).data,
  })

  useEffect(() => {
    if (!data) return
    setSocialLinks(data.social_links.map((link) => {
      const platform = normalizePlatform(link)
      return { ...link, platform, label: platform === 'other' ? link.label : SOCIAL_NETWORKS.find(([value]) => value === platform)![1] }
    }))
    setMenuPageIds(data.menu_pages.filter((page) => page.in_menu).map((page) => page.id))
  }, [data])

  const saveMutation = useMutation({
    mutationFn: async (payload: SiteSettingsPayload) =>
      (await apiClient.put<SiteSettingsData>('/site-settings', payload)).data,
    onSuccess: (saved) => {
      queryClient.setQueryData(['site-settings'], saved)
      toast.success('Site settings saved')
    },
    onError: () => toast.error('Failed to save site settings'),
  })

  const updateLink = (index: number, key: keyof SocialLink, value: string) => {
    setSocialLinks((current) => current.map((link, i) => {
      if (i !== index) return link
      if (key === 'platform') return { ...link, platform: value, label: value === 'other' ? '' : SOCIAL_NETWORKS.find(([platform]) => platform === value)?.[1] ?? '' }
      return { ...link, [key]: value }
    }))
  }

  const toggleMenuPage = (pageId: number) => {
    setMenuPageIds((current) => current.includes(pageId)
      ? current.filter((id) => id !== pageId)
      : [...current, pageId])
  }

  const save = () => saveMutation.mutate({ social_links: socialLinks, menu_page_ids: menuPageIds })
  const invalidSocialLink = socialLinks.some((link) => !link.label.trim() || !link.url.trim())

  if (isLoading || !data) {
    return <div className="flex justify-center p-12"><Spinner className="h-8 w-8 text-blue-600" /></div>
  }

  return (
    <div className="max-w-4xl mx-auto space-y-5">
      <div className="flex items-start gap-4">
        <div className="flex-1">
          <h1 className="text-xl font-bold text-gray-900">Site settings</h1>
          <p className="mt-1 text-sm text-gray-500">Manage the links shown on your generated website.</p>
        </div>
        <button
          type="button"
          className="btn-primary py-1.5"
          onClick={save}
          disabled={saveMutation.isPending || invalidSocialLink}
        >
          {saveMutation.isPending ? <Spinner className="h-4 w-4" /> : <Save size={16} />}
          Save site settings
        </button>
      </div>

      <section className="card p-5 space-y-4" aria-labelledby="social-links-heading">
        <div>
          <h2 id="social-links-heading" className="font-semibold text-gray-800">Social links</h2>
          <p className="mt-1 text-sm text-gray-500">These links appear in the site footer after the next generator run.</p>
        </div>
        {socialLinks.map((link, index) => (
          <div key={index} className="flex flex-col sm:flex-row items-start gap-3">
            <div className="flex-1 w-full">
              <label className="label" htmlFor={`social-platform-${index}`}>Social network {index + 1}</label>
              <select
                id={`social-platform-${index}`}
                className="input"
                value={link.platform ?? ''}
                onChange={(event) => updateLink(index, 'platform', event.target.value)}
              >
                <option value="" disabled>Select a network</option>
                {SOCIAL_NETWORKS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
              {link.platform === 'other' && <input
                className="input mt-2"
                aria-label={`Link name ${index + 1}`}
                value={link.label}
                onChange={(event) => updateLink(index, 'label', event.target.value)}
                placeholder="Link name"
                maxLength={80}
              />}
            </div>
            <div className="flex-[2] w-full">
              <label className="label" htmlFor={`social-url-${index}`}>Profile URL {index + 1}</label>
              <input
                id={`social-url-${index}`}
                type="url"
                className="input"
                value={link.url}
                onChange={(event) => updateLink(index, 'url', event.target.value)}
                placeholder="https://…"
                maxLength={2048}
              />
            </div>
            <button
              type="button"
              aria-label={`Remove ${link.label || `social link ${index + 1}`}`}
              className="btn-secondary mt-6 px-3"
              onClick={() => setSocialLinks((current) => current.filter((_, i) => i !== index))}
            >
              <Trash2 size={16} />
            </button>
          </div>
        ))}
        <button
          type="button"
          className="btn-secondary"
          onClick={() => setSocialLinks((current) => [...current, { platform: '', label: '', url: '' }])}
        >
          <Plus size={16} /> Add social link
        </button>
      </section>

      <section className="card p-5 space-y-3" aria-labelledby="menu-pages-heading">
        <div>
          <h2 id="menu-pages-heading" className="font-semibold text-gray-800">Pages in the website menu</h2>
          <p className="mt-1 text-sm text-gray-500">
            Hiding a page here keeps it published and reachable by its URL. It only removes the menu link. Custom pages from generator config are managed there.
          </p>
        </div>
        {data.menu_pages.length ? data.menu_pages.map((page) => (
          <label key={page.id} className="flex items-center gap-2 text-sm cursor-pointer">
            <input
              type="checkbox"
              className="rounded border-gray-300 text-blue-600 focus:ring-blue-500"
              aria-label={`Show in menu: ${page.title}`}
              checked={menuPageIds.includes(page.id)}
              onChange={() => toggleMenuPage(page.id)}
            />
            <span>{page.title}</span>
            <span className="text-xs text-gray-400">/{page.slug}</span>
          </label>
        )) : <p className="text-sm text-gray-500">There are no published pages to add.</p>}
        <Link to="/pages/new" className="inline-block text-sm text-blue-600 hover:underline">Create a page</Link>
      </section>
    </div>
  )
}
