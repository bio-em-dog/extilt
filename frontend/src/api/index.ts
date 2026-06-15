const BASE = '/api'

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}`)
  }
  const ct = res.headers.get('content-type') || ''
  if (ct.includes('application/json')) {
    return res.json()
  }
  return (await res.text()) as unknown as T
}

import type { BrowseResponse, FolderInfo, ImageInfo, MarkedImages, SessionInfo, SessionListResponse } from '../types'

export function fetchFolders(reviewer: string): Promise<FolderInfo[]> {
  return request<FolderInfo[]>(`/folders?reviewer=${encodeURIComponent(reviewer)}`)
}

export function fetchImages(folderName: string): Promise<ImageInfo[]> {
  return request<ImageInfo[]>(`/folders/${encodeURIComponent(folderName)}/images`)
}

export function thumbnailUrl(folderName: string, filename: string, mtime = 0, source?: string): string {
  let url = `${BASE}/thumbnails/${encodeURIComponent(folderName)}/${encodeURIComponent(filename)}?mtime=${mtime}`
  if (source) url += `&source=${encodeURIComponent(source)}`
  return url
}

export function fetchMarks(folderName: string): Promise<MarkedImages> {
  return request<MarkedImages>(`/marks/${encodeURIComponent(folderName)}`)
}

export function saveMarks(folderName: string, filenames: string[], reviewer?: string): Promise<MarkedImages> {
  return request<MarkedImages>(`/marks/${encodeURIComponent(folderName)}`, {
    method: 'POST',
    body: JSON.stringify({ folder_name: folderName, filenames, reviewer: reviewer || '' }),
  })
}

export function exportUrl(reviewer: string): string {
  return `${BASE}/marks/export/${encodeURIComponent(reviewer)}`
}

// Session API

export function fetchSessions(): Promise<SessionListResponse> {
  return request<SessionListResponse>('/sessions')
}

export async function createSession(imageRoot: string, label?: string, mode?: string, force?: boolean, thumbnailBin?: number, thumbnailWidth?: number): Promise<SessionInfo> {
  const res = await fetch(`${BASE}/sessions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ image_root: imageRoot, label: label || '', mode: mode || 'plain', force: !!force, thumbnail_bin: thumbnailBin ?? 2, thumbnail_width: thumbnailWidth ?? 256 }),
  })
  if (res.ok) return res.json()
  if (res.status === 409) {
    const body = await res.json()
    const err = new Error('DUPLICATE') as any
    err.existingSession = body.existing_session
    throw err
  }
  let detail = `${res.status} ${res.statusText}`
  try { detail = (await res.json()).detail } catch {}
  throw new Error(detail)
}

export function activateSession(sessionId: string): Promise<SessionInfo> {
  return request<SessionInfo>(`/sessions/${encodeURIComponent(sessionId)}/activate`, { method: 'PUT' })
}

export function fetchActiveSession(): Promise<SessionInfo | null> {
  return request<SessionInfo | null>('/sessions/active')
}

export function fetchSessionAssignments(): Promise<{ assignments: Record<string, string> }> {
  return request('/sessions/active/assignments')
}

export function saveSessionAssignments(assignments: Record<string, string>): Promise<void> {
  return request('/sessions/active/assign', {
    method: 'PUT',
    body: JSON.stringify({ assignments }),
  })
}

export function fetchSessionReviewers(): Promise<{ reviewers: string[] }> {
  return request('/sessions/active/reviewers')
}

export function deleteSession(sessionId: string): Promise<void> {
  return request(`/sessions/${encodeURIComponent(sessionId)}`, { method: 'DELETE' })
}

// Cache API

export interface CacheStatus {
  cached_count: number
  thumbnail_dir: string
}

export function fetchCacheStatus(sessionId?: string): Promise<CacheStatus> {
  const params = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''
  return request<CacheStatus>(`/thumbnails/cache-status${params}`)
}

export async function clearCache(): Promise<{ deleted: number }> {
  const res = await fetch(`${BASE}/thumbnails/clear-cache`, { method: 'POST' })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

export async function triggerPrewarm(): Promise<{ started: boolean; detail: string; total: number }> {
  const res = await fetch(`${BASE}/thumbnails/prewarm`, { method: 'POST' })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

export function fetchPrewarmStatus(): Promise<{ active: boolean; total_paths: number; session_id: string | null }> {
  return request('/thumbnails/prewarm-status')
}

export async function updateThumbnailBin(sessionId: string, bin: number): Promise<void> {
  await fetch(`${BASE}/sessions/${encodeURIComponent(sessionId)}/thumbnail-bin?bin=${bin}`, { method: 'PUT' })
}

export async function updateThumbnailWidth(sessionId: string, width: number): Promise<void> {
  await fetch(`${BASE}/sessions/${encodeURIComponent(sessionId)}/thumbnail-width?width=${width}`, { method: 'PUT' })
}

export async function stopPrewarm(): Promise<{ drained: number }> {
  const res = await fetch(`${BASE}/thumbnails/stop-prewarm`, { method: 'POST' })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

export async function applyMarksToStar(): Promise<{
  modified: number
  removed: number
  folders: { folder: string; removed: number; star_file: string }[]
  main_star_removed: number
}> {
  const res = await fetch(`${BASE}/marks/apply-to-star`, { method: 'POST' })
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try { detail = (await res.json()).detail } catch {}
    throw new Error(detail)
  }
  return res.json()
}

export async function detectMode(dirPath: string): Promise<{ mode: string }> {
  const res = await fetch(`${BASE}/sessions/detect-mode?dir_path=${encodeURIComponent(dirPath)}`)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

export async function browseDirectory(path?: string): Promise<BrowseResponse> {
  const params = path ? `?path=${encodeURIComponent(path)}` : ''
  const res = await fetch(`${BASE}/browse${params}`)
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try { detail = (await res.json()).detail } catch {}
    throw new Error(detail)
  }
  return res.json()
}
