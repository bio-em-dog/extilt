import { defineStore } from 'pinia'
import { ref, computed, shallowRef } from 'vue'
import { fetchFolders, fetchImages } from '../api'
import { useSelectionStore } from './selection'
import type { FolderInfo, ImageInfo } from '../types'

export const useFoldersStore = defineStore('folders', () => {
  const folders = ref<FolderInfo[]>([])
  const images = ref<ImageInfo[]>([])
  const allImagesByFolder = shallowRef<Map<string, ImageInfo[]>>(new Map())
  const folderMarks = shallowRef<Map<string, Set<string>>>(new Map())
  const currentFolderName = ref<string | null>(null)
  const loading = ref(false)

  // ── Sort ──
  const sortMode = ref<'alpha' | 'star' | 'position' | 'marks'>('position')

  function parsePositionNum(name: string): [number, number] | null {
    const m = name.match(/^Position_(\d+)(?:_(\d+))?/i)
    if (!m) return null
    return [parseInt(m[1]), m[2] ? parseInt(m[2]) : 0]
  }

  function setFolderMarks(folderName: string, filenames: string[]) {
    const next = new Map(folderMarks.value)
    next.set(folderName, new Set(filenames))
    folderMarks.value = next
  }

  function clearFolderMarks(folderName: string) {
    const next = new Map(folderMarks.value)
    next.delete(folderName)
    folderMarks.value = next
  }

  function getFolderMarks(folderName: string): Set<string> {
    return folderMarks.value.get(folderName) || new Set()
  }

  function markedCount(folderName: string): number {
    return getFolderMarks(folderName).size
  }

  const sortedFolders = computed(() => {
    const list = [...folders.value]
    switch (sortMode.value) {
      case 'alpha':
        list.sort((a, b) => a.name.localeCompare(b.name))
        break
      case 'star':
        list.sort((a, b) => a.order_index - b.order_index)
        break
      case 'position':
        list.sort((a, b) => {
          const pa = parsePositionNum(a.name)
          const pb = parsePositionNum(b.name)
          if (pa && pb) {
            if (pa[0] !== pb[0]) return pa[0] - pb[0]
            return pa[1] - pb[1]
          }
          if (pa) return -1
          if (pb) return 1
          return a.name.localeCompare(b.name)
        })
        break
      case 'marks':
        list.sort((a, b) => markedCount(b.name) - markedCount(a.name))
        break
    }
    return list
  })

  // ── Progressive image loading ──

  async function loadFolders(reviewer: string) {
    loading.value = true
    try {
      folders.value = await fetchFolders(reviewer)
    } finally {
      loading.value = false
    }
  }

  async function loadImages(folderName: string) {
    loading.value = true
    try {
      images.value = await fetchImages(folderName)
    } finally {
      loading.value = false
    }
  }

  async function loadAllImages() {
    loading.value = true
    try {
      const map = new Map<string, ImageInfo[]>()
      const concurrency = 4
      for (let i = 0; i < folders.value.length; i += concurrency) {
        const batch = folders.value.slice(i, i + concurrency)
        await Promise.allSettled(
          batch.map(async (f) => {
            try {
              map.set(f.name, await fetchImages(f.name))
            } catch {
              map.set(f.name, [])
            }
          })
        )
      }
      allImagesByFolder.value = map
    } finally {
      loading.value = false
    }
  }

  /** Load first N folders' images, then fire-and-forget the rest. */
  async function loadImagesProgressive(firstN = 5) {
    loading.value = true
    const map = new Map(allImagesByFolder.value) // preserve any pre-existing
    const list = sortedFolders.value
    const concurrency = 4

    // Phase 1 — await the visible batch
    const head = list.slice(0, firstN)
    for (let i = 0; i < head.length; i += concurrency) {
      const batch = head.slice(i, i + concurrency)
      await Promise.allSettled(
        batch.map(async (f) => {
          try { map.set(f.name, await fetchImages(f.name)) }
          catch { map.set(f.name, []) }
        })
      )
    }
    allImagesByFolder.value = new Map(map)
    loading.value = false

    // Phase 2 — fire-and-forget the rest in background
    const tail = list.slice(firstN)
    ;(async () => {
      for (let i = 0; i < tail.length; i += concurrency) {
        const batch = tail.slice(i, i + concurrency)
        await Promise.allSettled(
          batch.map(async (f) => {
            try { map.set(f.name, await fetchImages(f.name)) }
            catch { map.set(f.name, []) }
          })
        )
        allImagesByFolder.value = new Map(map)
      }
    })()
  }

  function imagesForFolder(folderName: string): ImageInfo[] {
    return allImagesByFolder.value.get(folderName) || []
  }

  /** Load a specific folder's images immediately if not already loaded. */
  async function ensureFolderImages(folderName: string): Promise<void> {
    if (allImagesByFolder.value.has(folderName)) return
    try {
      const imgs = await fetchImages(folderName)
      const map = new Map(allImagesByFolder.value)
      map.set(folderName, imgs)
      allImagesByFolder.value = map
    } catch {
      const map = new Map(allImagesByFolder.value)
      map.set(folderName, [])
      allImagesByFolder.value = map
    }
  }

  function clear() {
    folders.value = []
    images.value = []
    allImagesByFolder.value = new Map()
  }

  return {
    folders, images, allImagesByFolder, currentFolderName, loading,
    sortMode, sortedFolders, markedCount,
    folderMarks, setFolderMarks, clearFolderMarks, getFolderMarks,
    loadFolders, loadImages, loadAllImages, loadImagesProgressive,
    imagesForFolder, ensureFolderImages, clear,
  }
})
