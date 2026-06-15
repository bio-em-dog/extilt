export interface FolderInfo {
  name: string
  source_path: string
  source_type: string
  image_count: number
  order_index: number
}

export interface ImageInfo {
  name: string
  path: string
  is_mrc: boolean
}

export interface MarkedImages {
  reviewer?: string
  folder_name: string
  filenames: string[]
}

export interface FolderStatusResponse {
  folder_name: string
  statuses: Record<string, string>
}

export interface SessionInfo {
  id: string
  image_root: string
  mode: string
  thumbnail_bin: number
  thumbnail_width: number
  created_at: string
  label: string
  assignments: Record<string, string>
}

export interface SessionListResponse {
  sessions: SessionInfo[]
  active: string | null
}

export interface BrowseEntry {
  name: string
  path: string
}

export interface BrowseResponse {
  entries: BrowseEntry[]
  parent: string
}
