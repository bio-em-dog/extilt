<script setup lang="ts">
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { useFoldersStore } from '../stores/folders'
import { useSelectionStore } from '../stores/selection'
import { usePreferencesStore } from '../stores/preferences'
import { useDragSelect } from '../composables/useDragSelect'
import { useZoom } from '../composables/useZoom'
import { useShortcuts } from '../composables/useShortcuts'
import { fetchMarks, saveMarks, thumbnailUrl, fetchCacheStatus, fetchActiveSession, applyMarksToStar } from '../api'
import type { CacheStatus } from '../api'
import SelectionOverlay from './SelectionOverlay.vue'
import InfoTip from './InfoTip.vue'

const folders = useFoldersStore()
const selection = useSelectionStore()
const prefs = usePreferencesStore()

// Track Ctrl key for hover preview
const ctrlHeld = ref(false)
function onKeyDown(e: KeyboardEvent) {
  if (e.key === 'Control' || e.key === 'Meta') ctrlHeld.value = true
}
function onKeyUp(e: KeyboardEvent) {
  if (e.key === 'Control' || e.key === 'Meta') ctrlHeld.value = false
  // Also reset on blur — if user alt-tabs away, Ctrl state is lost
}
function onBlur() { ctrlHeld.value = false }
onMounted(() => {
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('keyup', onKeyUp)
  window.addEventListener('blur', onBlur)
})
onUnmounted(() => {
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
  window.removeEventListener('blur', onBlur)
  if (cacheTimer) { clearInterval(cacheTimer); cacheTimer = null }
  clearAllRetries()
})

const zoomContainerRef = ref<HTMLElement | null>(null)
const bottomSpacerRef = ref<HTMLElement | null>(null)
const saving = ref(false)
const undoStack = ref<string[][]>([])
const autoSaveFolder = ref<string | null>(null)

// Debounced auto-save: fires 500ms after last change per folder
const saveTimers = new Map<string, ReturnType<typeof setTimeout>>()
function scheduleAutoSave(folderName: string) {
  const existing = saveTimers.get(folderName)
  if (existing) clearTimeout(existing)
  saveTimers.set(folderName, setTimeout(() => {
    saveTimers.delete(folderName)
    doSave(folderName)
  }, 500))
}

function marksForFolder(folderName: string): string[] {
  const imgs = folders.imagesForFolder(folderName)
  const names = new Set(imgs.map(i => i.name))
  return selection.markedList.filter(f => names.has(f))
}

async function doSave(folderName: string) {
  saving.value = true
  autoSaveFolder.value = folderName
  try {
    const marks = marksForFolder(folderName)
    folders.setFolderMarks(folderName, marks)
    await saveMarks(folderName, marks, prefs.reviewerName)
  } finally {
    saving.value = false
    autoSaveFolder.value = null
  }
}

const { selecting, selectRect, selectMode, dragHovering, attach: attachDrag, detach: detachDrag } = useDragSelect({
  onSelect(filenames, mode) {
    undoStack.value.push([...selection.markedList])
    if (undoStack.value.length > 50) undoStack.value.shift()
    if (mode === 'select') {
      selection.add(filenames)
    } else {
      selection.remove(filenames)
    }
    // Persist to per-folder state immediately so switching folders
    // before the auto-save fires does not lose marks.
    const folder = folders.currentFolderName
    if (folder) {
      const imgs = folders.imagesForFolder(folder)
      const names = new Set(imgs.map(i => i.name))
      const current = Array.from(selection.markedList).filter(f => names.has(f))
      folders.setFolderMarks(folder, current)
      scheduleAutoSave(folder)
    }
  },
})

const sessionDefaultZoom = ref(256)

const { thumbSize, zoomIn, zoomOut, attach: attachZoom, detach: detachZoom } = useZoom({
  defaultSize: 256,
})

function resetThumbSize() {
  thumbSize.value = sessionDefaultZoom.value
}

useShortcuts([
  { key: '=', ctrl: true, handler: zoomIn },
  { key: '-', ctrl: true, handler: zoomOut },
  { key: '0', ctrl: true, handler: resetThumbSize },
  { key: 'z', ctrl: true, handler: undo },
])

function undo() {
  const prev = undoStack.value.pop()
  if (prev) {
    selection.set(prev)
    const folder = folders.currentFolderName
    if (folder) {
      const imgs = folders.imagesForFolder(folder)
      const names = new Set(imgs.map(i => i.name))
      const current = Array.from(selection.markedList).filter(f => names.has(f))
      folders.setFolderMarks(folder, current)
      scheduleAutoSave(folder)
    }
  }
}

function exportMarks() {
  const url = `/api/marks/export/${encodeURIComponent(prefs.reviewerName)}`
  window.open(url, '_blank')
}

// ── Import marks ──
const showImport = ref(false)
const importText = ref('')
const importRunning = ref(false)
const importMsg = ref('')

async function importMarks() {
  if (!importText.value.trim()) return
  importRunning.value = true
  importMsg.value = ''
  try {
    const res = await fetch('/api/marks/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: importText.value }),
    })
    const data = await res.json()
    if (res.ok) {
      importMsg.value = `Imported ${data.imported} marks to ${data.folders.length} folders.`
      showImport.value = false
      importText.value = ''
      await loadAllMarks()
    } else {
      importMsg.value = data.detail || 'Import failed'
    }
  } catch (e: any) {
    importMsg.value = e.message || 'Import failed'
  } finally {
    importRunning.value = false
  }
}

// ── Apply to STAR (ExcludeTiltImages only) ──
const isExcludeMode = ref(false)
const applyToStarRunning = ref(false)
const applyToStarMsg = ref('')

async function applyToStar() {
  applyToStarRunning.value = true
  applyToStarMsg.value = ''
  try {
    // Flush all pending auto-saves before applying
    for (const [folderName, timer] of saveTimers) {
      clearTimeout(timer)
      saveTimers.delete(folderName)
      await doSave(folderName)
    }
    const result = await applyMarksToStar()
    if (result.modified > 0) {
      let msg = `Removed ${result.removed} images from ${result.modified} folders.`
      if (result.main_star_removed > 0) msg += ` ${result.main_star_removed} series removed from main STAR.`
      applyToStarMsg.value = msg
    } else {
      applyToStarMsg.value = 'No marked images to apply.'
    }
  } catch (e: any) {
    applyToStarMsg.value = e.message || 'Failed to apply'
  } finally {
    applyToStarRunning.value = false
  }
}

async function loadAllMarks() {
  const all = new Set<string>()
  for (const folder of folders.sortedFolders) {
    try {
      const result = await fetchMarks(folder.name)
      folders.setFolderMarks(folder.name, result.filenames)
      for (const f of result.filenames) all.add(f)
    } catch { /* no marks yet - folder hasn't been reviewed */ }
  }
  selection.set(Array.from(all))
  undoStack.value = []
}

function trackCurrentFolder(e: MouseEvent) {
  const target = e.target as HTMLElement
  const thumb = target.closest('[data-folder]') as HTMLElement | null
  if (thumb) {
    folders.currentFolderName = thumb.dataset.folder || null
  }
}

// ── Cache status ──
const cacheStatus = ref<CacheStatus | null>(null)
let cacheTimer: ReturnType<typeof setInterval> | null = null

// ── Thumbnail retry ──
const thumbRetries = ref<Map<string, number>>(new Map())
const thumbRetryTimers = new Map<string, ReturnType<typeof setInterval>>()

function thumbRetryKey(folderName: string, imgName: string): string {
  return `${folderName}/${imgName}`
}

function onThumbError(folderName: string, imgName: string, el: EventTarget | null) {
  const img = el as HTMLImageElement
  if (!img) return
  img.style.opacity = '0'
  const key = thumbRetryKey(folderName, imgName)
  if (thumbRetryTimers.has(key)) return // already retrying
  const count = (thumbRetries.value.get(key) || 0) + 1
  thumbRetries.value.set(key, count)
  const timer = setInterval(() => {
    const c = (thumbRetries.value.get(key) || 0) + 1
    thumbRetries.value.set(key, c)
  }, 5000)
  thumbRetryTimers.set(key, timer)
}

function onThumbLoaded(folderName: string, imgName: string, el: EventTarget | null) {
  const img = el as HTMLImageElement
  if (!img) return
  img.style.opacity = '1'
  const key = thumbRetryKey(folderName, imgName)
  const timer = thumbRetryTimers.get(key)
  if (timer) { clearInterval(timer); thumbRetryTimers.delete(key) }
}

function thumbRetryParam(folderName: string, imgName: string): number {
  return thumbRetries.value.get(thumbRetryKey(folderName, imgName)) || 0
}

function clearAllRetries() {
  for (const timer of thumbRetryTimers.values()) clearInterval(timer)
  thumbRetryTimers.clear()
  thumbRetries.value = new Map()
}

const totalImages = computed(() =>
  folders.sortedFolders.reduce((sum, f) => sum + Math.max(0, f.image_count), 0)
)
const cachePercent = computed(() => {
  if (!cacheStatus.value || totalImages.value === 0) return 0
  return Math.round(cacheStatus.value.cached_count / totalImages.value * 100)
})

async function refreshCacheStatus() {
  try {
    cacheStatus.value = await fetchCacheStatus()
  } catch { /* no active session yet - cache status unavailable */ }
}

// ── Scroll-based folder highlight ──
let _scrollTick = 0

function _updateCurrentFolder() {
  const container = zoomContainerRef.value
  if (!container) return
  const headers = container.querySelectorAll<HTMLElement>('[data-folder-name]')
  const cRect = container.getBoundingClientRect()
  let best: string | null = null
  let bestTop = Infinity
  for (const h of headers) {
    const top = h.getBoundingClientRect().top - cRect.top
    // Pick the header whose top is closest to (but not above) the container top.
    if (top >= -20 && top < bestTop) {
      bestTop = top
      best = h.dataset.folderName || null
    }
  }
  // Only update when it actually changes — avoids unnecessary Vue re-renders
  // that can detach DOM elements during click handling.
  if (best && best !== folders.currentFolderName) {
    folders.currentFolderName = best
  }
}

function _onScroll() {
  cancelAnimationFrame(_scrollTick)
  _scrollTick = requestAnimationFrame(_updateCurrentFolder)
}

/** Ensure the last folder's header can reach the sticky position without
 *  excess empty space below it. */
function _updateBottomSpacer() {
  const container = zoomContainerRef.value
  const spacer = bottomSpacerRef.value
  if (!container || !spacer) return

  const anchors = container.querySelectorAll<HTMLElement>('.folder-anchor')
  if (anchors.length === 0) {
    spacer.style.height = '0px'
    return
  }

  const lastAnchor = anchors[anchors.length - 1]
  const containerHeight = container.clientHeight
  // Desired total content height so the last header sits at top:0
  const needed = lastAnchor.offsetTop + containerHeight
  // Natural content height excluding the spacer (last anchor's bottom edge).
  // scrollHeight would include the spacer itself → oscillation on resize.
  const natural = lastAnchor.offsetTop + lastAnchor.offsetHeight
  spacer.style.height = Math.max(0, needed - natural) + 'px'
}

onMounted(async () => {
  // Set default thumbnail display size from the active session's thumbnail_width
  try {
    const session = await fetchActiveSession()
    if (session) {
      sessionDefaultZoom.value = session.thumbnail_width ?? 256
      thumbSize.value = sessionDefaultZoom.value
      isExcludeMode.value = session.mode === 'relion_exclude'
    }
  } catch { /* use 256 default - no active session */ }

  refreshCacheStatus()
  cacheTimer = setInterval(refreshCacheStatus, 5000)

  watch(zoomContainerRef, (el) => {
    if (el) {
      attachZoom(el)
      attachDrag(el)
      el.addEventListener('mousedown', trackCurrentFolder, { capture: true })
      el.addEventListener('scroll', _onScroll, { passive: true })

      // Observe content resizes (lazy image loads, zoom, etc.) so the
      // bottom spacer always keeps the last header within sticky reach.
      const content = el.querySelector('.zoom-content')
      if (content) {
        new ResizeObserver(() => _updateBottomSpacer()).observe(content)
      }
    }
  }, { immediate: true })

  // Re-check when folder images finish loading (layout may shift)
  watch(() => folders.sortedFolders, async () => {
    await nextTick()
    _updateCurrentFolder()
  })
})

watch(() => folders.folders, async (newFolders) => {
  if (newFolders.length === 0) return
  await folders.loadImagesProgressive(5)
  await nextTick()
  await loadAllMarks()
}, { immediate: true })
</script>

<template>
  <div class="stream-page">
    <div class="toolbar">
      <!-- Folder count -->
      <span class="tb-group">
        <span class="tb-label">Folders</span>
        <span class="tb-value">{{ folders.sortedFolders.length }}</span>
      </span>
      <span class="tb-sep">|</span>
      <!-- Zoom -->
      <span class="tb-group">
        <span class="tb-label">Thumbnail size</span>
        <span class="tb-value">{{ thumbSize }}px</span>
        <button @click="zoomOut" title="Zoom out (Ctrl+-)">&minus;</button>
        <button @click="zoomIn" title="Zoom in (Ctrl+=)">+</button>
        <button @click="resetThumbSize" title="Reset (Ctrl+0)">Reset</button>
        <InfoTip>Ctrl+wheel or +/- buttons resize thumbnails. Drag to select (red border), Ctrl+drag to deselect. N = next unreviewed, Ctrl+Z = undo.</InfoTip>
      </span>
      <span class="tb-sep">|</span>
      <!-- Contrast -->
      <span class="tb-group">
        <span class="tb-label">View</span>
        <select :value="prefs.enhanceMode" @change="prefs.toggleEnhance()" class="contrast-select">
          <option value="default">Default</option>
          <option value="enhanced">Enhanced</option>
        </select>
        <InfoTip><b>Default</b>: IMOD-style Mean/SD auto contrast (target mean 150, SD 45). <b>Enhanced</b>: adds CSS contrast(1.3) on top — purely visual, no re-generation.</InfoTip>
      </span>
      <span class="tb-sep">|</span>
      <!-- Marks -->
      <span class="tb-group">
        <span class="tb-label">Marked</span>
        <span class="marked-count">{{ selection.markedList.length }}</span>
        <span v-if="saving" class="saving-indicator">saving...</span>
      </span>
      <span class="tb-sep">|</span>
      <!-- Cache -->
      <span class="tb-group">
        <span class="tb-label">Thumbnails</span>
        <span class="tb-value" :class="{ 'cache-warm': cachePercent >= 80, 'cache-cold': cachePercent < 80 }">
          {{ cacheStatus ? cacheStatus.cached_count : '?' }}
        </span>
        <span class="tb-label">/ {{ totalImages }}</span>
        <span v-if="cachePercent > 0" class="cache-pct">({{ cachePercent }}%)</span>
        <InfoTip>Total images: {{ totalImages }}. Cached on disk: {{ cacheStatus?.cached_count || 0 }}.</InfoTip>
      </span>
      <span style="flex:1"></span>
      <button v-if="isExcludeMode" @click="applyToStar" :disabled="applyToStarRunning || selection.markedList.length === 0" class="btn-apply-star" :title="applyToStarMsg || 'Remove marked images from per-series STAR files'">{{ applyToStarRunning ? 'Applying...' : 'Apply to STAR' }}</button>
      <button @click="exportMarks">Export marks</button>
      <button @click="showImport = true">Import marks</button>
      <span v-if="importMsg" class="apply-star-msg" :style="{ color: importMsg.startsWith('Imported') ? '#6a6' : '#f66' }">{{ importMsg }}</span>
      <span v-if="applyToStarMsg" class="apply-star-msg">{{ applyToStarMsg }}</span>
    </div>

    <div ref="zoomContainerRef" :class="['zoom-container', { deselecting: selecting && selectMode === 'deselect' }]">
      <div class="zoom-content">
        <template v-for="folder in folders.sortedFolders" :key="folder.name">
          <div :id="'folder-' + folder.name" class="folder-anchor">
            <div class="folder-header" :data-folder-name="folder.name">
              <span class="folder-title">{{ folder.name }}</span>
              <span class="folder-info">{{ folder.image_count >= 0 ? folder.image_count + ' images' : '' }}</span>
            </div>
            <div class="thumb-grid">
              <div
                v-for="img in folders.imagesForFolder(folder.name)"
                :key="img.name"
                :data-filename="img.name"
                :data-folder="folder.name"
                :class="['thumb-item', {
                  marked: selection.isMarked(img.name),
                  'ctrl-held': ctrlHeld,
                  'drag-hovering': dragHovering.has(img.name),
                }]"
                :style="{ width: thumbSize + 'px' }"
              >
                <img
                  :src="thumbnailUrl(folder.name, img.name, 0, img.path.startsWith('/') ? img.path : undefined) + '&retry=' + thumbRetryParam(folder.name, img.name)"
                  :alt="img.name"
                  class="thumb-img"
                  :style="{ width: (thumbSize - 8) + 'px', filter: prefs.enhanceMode === 'enhanced' ? 'contrast(1.3)' : 'none' }"
                  loading="lazy"
                  draggable="false"
                  @error="onThumbError(folder.name, img.name, $event.target)"
                  @load="onThumbLoaded(folder.name, img.name, $event.target)"
                />
                <span class="thumb-label">{{ img.name }}</span>
              </div>
            </div>
          </div>
        </template>
        <div v-if="folders.sortedFolders.length === 0" class="empty">No folders. Create a session first.</div>
        <div ref="bottomSpacerRef" class="bottom-spacer"></div>
      </div>
    </div>

    <SelectionOverlay :rect="selectRect" :visible="selecting" :mode="selectMode" />
  </div>

  <!-- Import marks modal -->
  <Teleport to="body">
    <div v-if="showImport" @click.self="showImport = false" style="position:fixed;inset:0;background:rgba(0,0,0,0.6);display:flex;align-items:center;justify-content:center;z-index:1000">
      <div style="background:#1a1a2e;border:1px solid #3a3a5c;border-radius:10px;padding:24px;width:560px;max-width:90vw;display:flex;flex-direction:column;gap:12px">
        <h3 style="color:#ccc;margin:0;font-size:16px">Import Marks</h3>
        <p style="color:#999;font-size:12px;margin:0">Paste exported marks (one <code>folder/image</code> per line). Merges with existing marks.</p>
        <textarea v-model="importText" placeholder="Position2_10_13/Position2_10_13_014_-33.00_20250715_221746_EER&#10;..." rows="10" style="width:100%;background:#0d0d1a;color:#e0e0e0;border:1px solid #3a3a5c;border-radius:4px;padding:10px;font-size:12px;font-family:monospace;resize:vertical;box-sizing:border-box"></textarea>
        <div style="display:flex;gap:8px;justify-content:flex-end">
          <button @click="showImport = false" style="background:#2a2a4a;color:#ccc;border:1px solid #3a3a5c;padding:8px 16px;border-radius:4px;cursor:pointer;font-size:13px">Cancel</button>
          <button @click="importMarks" :disabled="importRunning || !importText.trim()" style="background:#2a4a5a;color:#adf;border:1px solid #3a5a7a;padding:8px 16px;border-radius:4px;cursor:pointer;font-size:13px">{{ importRunning ? 'Importing...' : 'Import' }}</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.stream-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  width: 100%;
}

/* ── Toolbar ── */
.toolbar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: #1a1a2e;
  border-bottom: 1px solid #2a2a4a;
  flex-shrink: 0;
  flex-wrap: wrap;
  z-index: 10;
  min-height: 36px;
}

.tb-group {
  display: flex;
  align-items: center;
  gap: 5px;
}

.tb-label {
  font-size: 11px;
  color: #777;
  text-transform: uppercase;
  letter-spacing: 0.3px;
}

.tb-value {
  font-size: 13px;
  color: #ddd;
  font-weight: 500;
}

.tb-sep {
  color: #333;
  font-size: 16px;
  margin: 0 2px;
  user-select: none;
}

.toolbar button {
  background: #2a2a4a;
  color: #ccc;
  border: 1px solid #3a3a5c;
  padding: 3px 10px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  white-space: nowrap;
}

.toolbar button:hover {
  background: #3a3a5c;
  color: #fff;
}

.toggle-label {
  cursor: pointer;
  user-select: none;
}

.contrast-select {
  background: #2a2a4a;
  color: #ccc;
  border: 1px solid #3a3a5c;
  border-radius: 4px;
  padding: 2px 6px;
  font-size: 12px;
  cursor: pointer;
  outline: none;
}

.contrast-select:focus {
  border-color: #7799ff;
}

.marked-count {
  font-size: 14px;
  color: #f66;
  font-weight: 600;
}

.saving-indicator {
  font-size: 10px;
  color: #888;
  font-style: italic;
}

/* ── Zoom container ── */
.zoom-container {
  flex: 1;
  overflow: auto;
  position: relative;
  background: #0d0d1a;
}

.zoom-content {
  min-width: 100%;
}

/* ── Folder sections ── */
.folder-anchor {
  /* Non-sticky wrapper so scrollIntoView finds the real position. */
}
.folder-header {
  position: sticky;
  top: 0;
  z-index: 5;
  background: #1a1a2e;
  border-bottom: 1px solid #2a2a4a;
  padding: 8px 16px;
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 2px;
}

.folder-title {
  font-weight: 600;
  font-size: 14px;
  color: #e0e0e0;
}

.folder-info {
  font-size: 11px;
  color: #888;
}

/* ── Thumbnails ── */
.thumb-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px 12px 16px;
  align-content: flex-start;
}

.thumb-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 4px;
  border-radius: 4px;
  background: #13132a;
  transition: box-shadow 0.1s;
  user-select: none;
  cursor: pointer;
}

.thumb-item:hover {
  box-shadow: 0 0 0 2px rgba(255, 80, 80, 0.5);
}

.thumb-item.ctrl-held:hover {
  box-shadow: none;
}

.thumb-item.marked {
  box-shadow: 0 0 0 3px #f44;
  background: #1a0a0a;
}

.thumb-item.marked.ctrl-held:hover {
  box-shadow: 0 0 0 3px rgba(68, 136, 255, 0.4);
  background: #0a0a1a;
}

/* Drag rectangle highlights */
.thumb-item.drag-hovering {
  box-shadow: 0 0 0 2px rgba(255, 80, 80, 0.6);
}
/* Deselect mode: only highlight already-marked items (they will be unmarked) */
.deselecting .thumb-item.drag-hovering.marked {
  box-shadow: 0 0 0 2px rgba(68, 136, 255, 0.5);
}
.deselecting .thumb-item.drag-hovering:not(.marked) {
  box-shadow: none;
}

.thumb-img {
  display: block;
  height: auto;
  aspect-ratio: 1;
  border-radius: 2px;
  pointer-events: none;
  image-rendering: auto;
  background: #141425;
  transition: opacity 0.2s;
}

.thumb-label {
  font-size: 10px;
  color: #999;
  margin-top: 3px;
  max-width: calc(100% - 4px);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-align: center;
}
.btn-apply-star {
  background: #4a2a4a;
  color: #f9a;
  border: 1px solid #6a3a6a;
  padding: 3px 12px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
}
.btn-apply-star:hover:not(:disabled) { background: #5a3a5a; }
.btn-apply-star:disabled { opacity: 0.4; cursor: default; }
.apply-star-msg {
  font-size: 11px;
  color: #f9a;
  margin-left: 6px;
}

.import-textarea {
  width: 100%;
  background: #0d0d1a;
  color: #e0e0e0;
  border: 1px solid #3a3a5c;
  border-radius: 4px;
  padding: 10px;
  font-size: 12px;
  font-family: monospace;
  resize: vertical;
  box-sizing: border-box;
}
.empty {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 200px;
  color: #555;
}

/* Cache status */
.cache-warm { color: #6a6; }
.cache-cold { color: #fa0; }
.cache-pct { font-size: 10px; color: #888; }

</style>
