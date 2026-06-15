<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { fetchSessions, createSession, activateSession, fetchFolders, deleteSession, triggerPrewarm, fetchPrewarmStatus, stopPrewarm, fetchCacheStatus, updateThumbnailBin, updateThumbnailWidth, detectMode } from '../api'
import type { SessionInfo, FolderInfo } from '../types'
import InfoTip from './InfoTip.vue'
import FolderBrowser from './FolderBrowser.vue'

const emit = defineEmits<{ proceed: [] }>()

const MODE_LABELS: Record<string, string> = {
  plain: 'Plain Folders',
  relion: 'Relion (AlignTilt)',
  relion_exclude: 'Relion (ExcludeTilt)',
}

const sessions = ref<SessionInfo[]>([])
const activeId = ref<string | null>(null)
const loading = ref(false)
const newRoot = ref('')
const newLabel = ref('')
const newMode = ref('plain')
const creating = ref(false)
const error = ref('')
const pathError = ref('')
const showBrowser = ref(false)
const success = ref('')
const folderDupWarning = ref('')

// Mode mismatch — detected at submit time
const detectedMode = ref<string | null>(null)
const showModeMismatch = ref(false)
let _pendingCreate: (() => void) | null = null

function switchToDetectedMode() {
  if (detectedMode.value) newMode.value = detectedMode.value
  showModeMismatch.value = false
  if (_pendingCreate) { _pendingCreate(); _pendingCreate = null }
}

function keepCurrentMode() {
  showModeMismatch.value = false
  if (_pendingCreate) { _pendingCreate(); _pendingCreate = null }
}

async function autoDetect() {
  if (!newRoot.value.trim()) {
    pathError.value = 'Enter a Data Directory path first'
    return
  }
  pathError.value = ''
  try {
    const res = await detectMode(newRoot.value.trim())
    if (res.mode !== 'unknown') {
      newMode.value = res.mode
    }
  } catch (e: any) {
    pathError.value = e.message || 'Detection failed'
  }
}

function openBrowser() {
  showBrowser.value = true
}

function onFolderSelected(path: string) {
  newRoot.value = path
  showBrowser.value = false
}

// Assignment state
const showAssign = ref(false)
const folderCount = ref(0)
const reviewerCount = ref<number | ''>('')
const weightStr = ref('')
const assignLoading = ref(false)
const assignments = ref<Record<string, string>>({})
const reviewers = ref<string[]>([])

// Prewarm state
const prewarmRunning = ref(false)
const prewarmSessionId = ref<string | null>(null)
const prewarmTotal = ref(0)
const prewarmCached = ref(0)
let _cacheTimer: ReturnType<typeof setInterval> | null = null

// Prewarm conflict dialog
const showPrewarmConflict = ref(false)
const prewarmConflictLabel = ref('')
let _pendingPrewarm: (() => void) | null = null

// Prewarm reminder dialog (start reviewing while another session prewarms)
const showPrewarmReminder = ref(false)
const prewarmReminderLabel = ref('')
let _pendingProceed: (() => void) | null = null

const activeMode = computed(() => {
  const s = sessions.value.find(s => s.id === activeId.value)
  return s?.mode || 'plain'
})

// Bin state for active session
const sessionBin = ref(2)
const sessionBinOriginal = ref(2)
const binChanged = computed(() => sessionBin.value !== sessionBinOriginal.value)

// Width state
const sessionWidth = ref(256)
const sessionWidthOriginal = ref(256)
const widthChanged = computed(() => sessionWidth.value !== sessionWidthOriginal.value)

const prewarmCachedPct = computed(() => {
  if (!activeId.value || prewarmTotal.value <= 0) return 0
  return Math.min(100, Math.round(prewarmCached.value / prewarmTotal.value * 100))
})
// Duplicate session handling
const duplicateSession = ref<SessionInfo | null>(null)

// Delete state
const deleteTarget = ref<SessionInfo | null>(null)
const deleteConfirmName = ref('')
const deleting = ref(false)

async function loadSessions() {
  loading.value = true
  try {
    const data = await fetchSessions()
    sessions.value = data.sessions
    activeId.value = data.active
    // Populate the Session Setup panel when returning from review view
    // (the session is already active server-side, just needs frontend state).
    if (data.active) {
      const active = data.sessions.find(s => s.id === data.active)
      if (active) {
        showAssign.value = true
        assignments.value = { ...(active.assignments || {}) }
        sessionBin.value = active.thumbnail_bin ?? 2
        sessionBinOriginal.value = active.thumbnail_bin ?? 2
        sessionWidth.value = active.thumbnail_width ?? 256
        sessionWidthOriginal.value = active.thumbnail_width ?? 256
        prewarmRunning.value = false
        prewarmCached.value = 0
        prewarmTotal.value = 0
        await _onSessionActivated()
        // Sync prewarmRunning from server (page load / returning from review)
        try {
          const status = await fetchPrewarmStatus()
          prewarmSessionId.value = status.session_id
          prewarmRunning.value = status.active && status.session_id === data.active
          if (prewarmRunning.value) {
            prewarmTotal.value = status.total_paths
          }
        } catch { /* ignore */ }
      }
    }
  } catch {
    error.value = 'Failed to load sessions'
  } finally {
    loading.value = false
  }
}

async function selectSession(session: SessionInfo) {
  // Reset prewarm state for the newly selected session
  prewarmCached.value = 0
  prewarmTotal.value = 0
  sessionBin.value = session.thumbnail_bin ?? 2
  sessionBinOriginal.value = session.thumbnail_bin ?? 2
  sessionWidth.value = session.thumbnail_width ?? 256
  sessionWidthOriginal.value = session.thumbnail_width ?? 256
  await activateSession(session.id)
  activeId.value = session.id
  showAssign.value = true
  assignments.value = { ...(session.assignments || {}) }
  // Sync prewarm status immediately so button state is instant
  try {
    const status = await fetchPrewarmStatus()
    prewarmSessionId.value = status.session_id
    prewarmRunning.value = status.active && status.session_id === activeId.value
    if (prewarmRunning.value) {
      prewarmTotal.value = status.total_paths
    }
  } catch { prewarmRunning.value = false }
  await _onSessionActivated()
}

function _doCreate() {
  creating.value = true
  error.value = ''
  pathError.value = ''
  duplicateSession.value = null
  createSession(newRoot.value.trim(), newLabel.value.trim(), newMode.value, false, 2, 256)
    .then(async (session) => {
      await activateSession(session.id)
      activeId.value = session.id
      showAssign.value = true
      assignments.value = {}
      prewarmRunning.value = false
      prewarmCached.value = 0
      prewarmTotal.value = 0
      folderCount.value = 0
      sessionBin.value = session.thumbnail_bin ?? 2
      sessionBinOriginal.value = session.thumbnail_bin ?? 2
      sessionWidth.value = session.thumbnail_width ?? 256
      sessionWidthOriginal.value = session.thumbnail_width ?? 256
      // Insert at top of session list and auto-select
      sessions.value.unshift(session)
      // Reset create form
      newRoot.value = ''
      newLabel.value = ''
      newMode.value = 'plain'
    })
    .catch((e: any) => {
      if (e.message === 'DUPLICATE' && e.existingSession) {
        duplicateSession.value = e.existingSession
      } else {
        error.value = e.message || 'Failed to create session'
        pathError.value = e.message || 'Failed to create session'
      }
    })
    .finally(() => { creating.value = false })
}

async function createNew() {
  if (!newRoot.value.trim()) return
  const path = newRoot.value.trim()
  try {
    const res = await detectMode(path)
    detectedMode.value = res.mode
    if (res.mode !== 'unknown' && res.mode !== newMode.value) {
      _pendingCreate = _doCreate
      showModeMismatch.value = true
      return
    }
  } catch { /* detection failed — proceed anyway */ }
  _doCreate()
}

async function openExisting() {
  if (!duplicateSession.value) return
  await activateSession(duplicateSession.value.id)
  activeId.value = duplicateSession.value.id
  const session = duplicateSession.value
  duplicateSession.value = null
  showAssign.value = true
  assignments.value = { ...(session.assignments || {}) }
  prewarmRunning.value = false
  prewarmCached.value = 0
  sessionBin.value = session.thumbnail_bin ?? 2
  sessionBinOriginal.value = session.thumbnail_bin ?? 2
  sessionWidth.value = session.thumbnail_width ?? 256
  sessionWidthOriginal.value = session.thumbnail_width ?? 256
  await _onSessionActivated()
}

async function forceCreate() {
  duplicateSession.value = null
  creating.value = true
  try {
    const session = await createSession(newRoot.value.trim(), newLabel.value.trim(), newMode.value, true, 2, 256)
    await activateSession(session.id)
    activeId.value = session.id
    showAssign.value = true
    assignments.value = {}
    prewarmRunning.value = false
    prewarmCached.value = 0
    prewarmTotal.value = 0
    folderCount.value = 0
    sessionBin.value = session.thumbnail_bin ?? 2
    sessionBinOriginal.value = session.thumbnail_bin ?? 2
    sessionWidth.value = session.thumbnail_width ?? 256
    sessionWidthOriginal.value = session.thumbnail_width ?? 256
    sessions.value.unshift(session)
    newRoot.value = ''
    newLabel.value = ''
    newMode.value = 'plain'
  } catch (e: any) {
    error.value = e.message || 'Failed to create session'
  } finally {
    creating.value = false
  }
}

function parseWeights(): number[] {
  const s = weightStr.value.trim() || '2:1'
  return s.split(':').map(x => parseInt(x.trim()) || 1)
}

async function autoAssign() {
  assignLoading.value = true
  success.value = ''
  error.value = ''
  try {
    const weights = parseWeights()
    const res = await fetch('/api/sessions/active/auto-assign', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ count: reviewerCount.value || 2, weights }),
    })
    if (!res.ok) throw new Error((await res.json()).detail || 'Failed')
    const data = await res.json()
    assignments.value = data.assignments
    reviewers.value = data.reviewers
    success.value = `Assigned ${Object.keys(data.assignments).length} folders to ${data.reviewers.length} reviewers`
    setTimeout(() => success.value = '', 4000)
  } catch (e: any) {
    error.value = e.message || 'Auto-assign failed'
  } finally {
    assignLoading.value = false
  }
}

function _clearCacheTimer() {
  if (_cacheTimer) { clearInterval(_cacheTimer); _cacheTimer = null }
}

async function _onSessionActivated() {
  // Fetch folders and set total from image counts (not from backend prewarm
  // global, which is stale after a session switch).
  folderDupWarning.value = ''
  try {
    const folders = await fetchFolders('')
    folderCount.value = folders.length
    const total = folders.reduce((sum, f) => sum + Math.max(0, f.image_count), 0)
    prewarmTotal.value = total
    // Warn about duplicate folder names (Relion import issue)
    const counts = new Map<string, number>()
    for (const f of folders) counts.set(f.name, (counts.get(f.name) || 0) + 1)
    const dups = Array.from(counts.entries()).filter(([, c]) => c > 1)
    if (dups.length > 0) {
      const detail = dups.map(([n, c]) => `${n} ×${c}`).join(', ')
      folderDupWarning.value = `Duplicate folder entries: ${detail}. This is caused by Relion import grouping sub-tilt-series under the same name.`
    }
  } catch {
    folderCount.value = 0
  }
  _startCachePolling()
}

async function _pollCacheProgress() {
  try {
    const cs = await fetchCacheStatus(activeId.value || undefined)
    const status = await fetchPrewarmStatus()
    prewarmSessionId.value = status.session_id
    if (!status.active) {
      prewarmRunning.value = false
      prewarmSessionId.value = null
    }
    prewarmCached.value = cs.cached_count
    // Only update prewarmTotal from server if prewarm belongs to the current session;
    // otherwise keep the value set by _onSessionActivated (folder image count).
    if (status.total_paths > 0 && status.session_id === activeId.value) {
      prewarmTotal.value = status.total_paths
    }
  } catch { /* ignore - cache polling is best-effort */ }
}

function _startCachePolling() {
  _clearCacheTimer()
  _cacheTimer = setInterval(_pollCacheProgress, 3000)
  _pollCacheProgress() // immediate first poll
}

function _getSessionLabel(id: string | null): string {
  if (!id) return 'Unknown'
  const s = sessions.value.find(s => s.id === id)
  return s?.label || id
}

async function _doStartPrewarm() {
  prewarmRunning.value = true
  try {
    if (binChanged.value && activeId.value) {
      await updateThumbnailBin(activeId.value, sessionBin.value)
      sessionBinOriginal.value = sessionBin.value
    }
    if (widthChanged.value && activeId.value) {
      await updateThumbnailWidth(activeId.value, sessionWidth.value)
      sessionWidthOriginal.value = sessionWidth.value
    }
    const res = await triggerPrewarm()
    if (res.started) {
      prewarmTotal.value = res.total
      prewarmSessionId.value = activeId.value
      _startCachePolling()
    } else {
      prewarmRunning.value = false
    }
  } catch (e: any) {
    prewarmRunning.value = false
  }
}

function startPrewarm() {
  if (prewarmRunning.value && prewarmSessionId.value !== activeId.value) {
    // Another session is prewarming — show conflict dialog
    prewarmConflictLabel.value = _getSessionLabel(prewarmSessionId.value)
    _pendingPrewarm = _doStartPrewarm
    showPrewarmConflict.value = true
    return
  }
  _doStartPrewarm()
}

function resolveConflictAndBuild() {
  showPrewarmConflict.value = false
  // Stop the other session's prewarm, then start ours
  stopPrewarm().then(() => {
    if (_pendingPrewarm) { _pendingPrewarm(); _pendingPrewarm = null }
  })
}

function cancelConflict() {
  showPrewarmConflict.value = false
  _pendingPrewarm = null
}

async function doStopPrewarm() {
  try {
    await stopPrewarm()
    prewarmRunning.value = false
  } catch (e: any) { /* ignore - stop is best-effort */ }
}

function _proceedToReview() {
  emit('proceed')
}

async function startReviewing() {
  // If another session is prewarming, show reminder (no choice needed)
  if (prewarmRunning.value && prewarmSessionId.value !== activeId.value) {
    prewarmReminderLabel.value = _getSessionLabel(prewarmSessionId.value)
    _pendingProceed = _proceedToReview
    showPrewarmReminder.value = true
    return
  }
  if (!prewarmRunning.value) {
    await startPrewarm()
  }
  emit('proceed')
}

function dismissReminder() {
  showPrewarmReminder.value = false
  // Just proceed — thumbnails generate on-demand for this session
  if (_pendingProceed) { _pendingProceed(); _pendingProceed = null }
}

function openDelete(session: SessionInfo, event: Event) {
  event.stopPropagation()
  deleteTarget.value = session
  deleteConfirmName.value = ''
}

function cancelDelete() {
  deleteTarget.value = null
  deleteConfirmName.value = ''
}

async function confirmDelete() {
  if (!deleteTarget.value || deleteConfirmName.value !== deleteTarget.value.id) return
  deleting.value = true
  try {
    await deleteSession(deleteTarget.value.id)
    deleteTarget.value = null
    deleteConfirmName.value = ''
    await loadSessions()
    // If deleted the active session, reset
    if (activeId.value) {
      const stillExists = sessions.value.find(s => s.id === activeId.value)
      if (!stillExists) {
        activeId.value = null
        showAssign.value = false
      }
    }
  } catch (e: any) {
    error.value = e.message || 'Delete failed'
  } finally {
    deleting.value = false
  }
}

onMounted(loadSessions)
</script>

<template>
  <div class="session-page">
    <h1>ExTilt — Sessions</h1>

    <div v-if="loading" class="loading">Loading sessions...</div>

    <template v-else>
      <!-- Create new session (top) -->
      <div class="section new-session-section">
        <h2>Create New Session</h2>
        <form @submit.prevent="createNew">
          <span class="field-label">Data Directory</span>
          <InfoTip>Root directory containing your tilt series data. In <b>plain</b> mode, each subdirectory becomes a tilt series. In <b>Relion</b> modes, enter the path to relion jobxxx directory (contains the main .star file).</InfoTip>
          <div class="control-grid">
            <input v-model="newRoot" type="text" class="input-path" placeholder="/absolute/path/to/data" @input="pathError = ''" style="grid-column: 1 / 4" />
            <button type="button" class="btn-browse" :disabled="showBrowser" @click="openBrowser">Browse...</button>
          </div>

          <p v-if="pathError" class="field-error">{{ pathError }}</p>

          <span class="field-label">Directory Type</span>
          <InfoTip><b>Plain Folders</b><br>any directory of image files in subdirectories.<br><b>Relion (AlignTilt)</b><br>reads aligned_tilt_series.star from an AlignTiltSeries job.<br><b>Relion (ExcludeTilt)</b><br>reads selected_tilt_series.star from an ExcludeTiltImages job; can write marks back to STAR files.</InfoTip>
          <div class="control-grid">
            <label :class="{ active: newMode === 'plain' }">
              <input type="radio" v-model="newMode" value="plain" /> Plain Folders
            </label>
            <label :class="{ active: newMode === 'relion' }">
              <input type="radio" v-model="newMode" value="relion" /> Relion (AlignTilt)
            </label>
            <label :class="{ active: newMode === 'relion_exclude' }">
              <input type="radio" v-model="newMode" value="relion_exclude" /> Relion (ExcludeTilt)
            </label>
            <button type="button" class="btn-mode-detect" @click="autoDetect">Auto</button>
          </div>

          <span class="field-label">Session Name</span>
          <span class="info-placeholder"></span>
          <div class="control-grid">
            <input v-model="newLabel" type="text" class="input-label-inline" placeholder="Optional" style="grid-column: 1 / 3" />
            <button type="submit" :disabled="creating || !newRoot.trim()" style="grid-column: 3 / 5">
              {{ creating ? 'Creating...' : 'Create' }}
            </button>
          </div>
        </form>

        <!-- Mode mismatch confirmation -->
        <Teleport to="body">
          <div v-if="showModeMismatch" class="modal-overlay" @click.self="keepCurrentMode">
            <div class="modal-box mismatch-box">
              <h3>Folder type mismatch</h3>
              <p>The selected folder appears to be a <strong>{{ MODE_LABELS[detectedMode || ''] || 'unknown' }}</strong> directory, but you selected <strong>{{ MODE_LABELS[newMode] }}</strong>.</p>
              <div class="mismatch-actions">
                <button class="btn-primary" @click="switchToDetectedMode">Switch to {{ MODE_LABELS[detectedMode || ''] || 'detected' }}</button>
                <button class="btn-secondary" @click="keepCurrentMode">Keep {{ MODE_LABELS[newMode] }}</button>
              </div>
            </div>
          </div>
        </Teleport>

        <FolderBrowser v-model="showBrowser" @selected="onFolderSelected" />

        <!-- Prewarm conflict dialog -->
        <Teleport to="body">
          <div v-if="showPrewarmConflict" class="modal-overlay" @click.self="cancelConflict">
            <div class="modal-box">
              <h3>Prewarm Active</h3>
              <p>Session <strong>"{{ prewarmConflictLabel }}"</strong> is already building thumbnails. Stop it and start here?</p>
              <div class="modal-actions">
                <button class="btn-cancel" @click="cancelConflict">Cancel</button>
                <button class="btn-confirm" @click="resolveConflictAndBuild">Stop & Build</button>
              </div>
            </div>
          </div>
        </Teleport>

        <!-- Prewarm reminder dialog (start reviewing) -->
        <Teleport to="body">
          <div v-if="showPrewarmReminder" class="modal-overlay" @click.self="dismissReminder">
            <div class="modal-box">
              <h3>Background Prewarm Active</h3>
              <p>Session <strong>"{{ prewarmReminderLabel }}"</strong> is building thumbnails in the background. You can proceed — thumbnails will continue generating.</p>
              <div class="modal-actions">
                <button class="btn-confirm" @click="dismissReminder">Continue</button>
              </div>
            </div>
          </div>
        </Teleport>

        <p v-if="error && !showAssign && !duplicateSession && !pathError" class="error">{{ error }}</p>

        <!-- Duplicate session warning -->
        <div v-if="duplicateSession" class="duplicate-notice">
          <p>A session for this directory already exists:</p>
          <p class="dup-name">{{ duplicateSession.label }} ({{ duplicateSession.id }})</p>
          <div class="dup-actions">
            <button @click="openExisting" class="btn-start">Open existing</button>
            <button @click="forceCreate" class="btn-force">Create anyway</button>
            <button @click="duplicateSession = null">Cancel</button>
          </div>
        </div>
      </div>

      <!-- Session panel (always visible, grayed when no session) -->
      <div :class="['section', 'session-panel', { inactive: !activeId }]">
        <h2>Session Setup</h2>
        <p v-if="folderDupWarning" class="dup-warning">{{ folderDupWarning }}</p>
        <p v-if="activeId" class="hint">{{ folderCount }} Folders/Tilt Series</p>
        <p v-else class="hint hint-dim">Select a session above or below to start.</p>

        <div class="panel-columns">
          <!-- Left: Reviewers -->
          <div class="panel-column">
            <h3 class="column-title">Reviewers</h3>
            <p class="column-hint">Optional — skip to work solo</p>
            <div class="assign-form">
              <div class="assign-row">
                <span class="assign-label">Reviewer Count</span>
                <span class="info-placeholder"></span>
                <input v-model.number="reviewerCount" type="number" min="1" max="20" placeholder="2" class="num-input" :disabled="!activeId" />
              </div>
              <div class="assign-row">
                <span class="assign-label">Workload Ratio</span>
                <InfoTip>Colon-separated workload ratios. E.g. <b>2:1:1</b> with 3 reviewers and 100 folders gives reviewer1 50, reviewer2 25, reviewer3 25 folders. <b>1:1</b> splits evenly.</InfoTip>
                <input v-model="weightStr" type="text" placeholder="2:1" class="weight-input" :disabled="!activeId" />
              </div>
            </div>
            <div v-if="Object.keys(assignments).length > 0" class="assign-summary">
              <div v-for="(rv, ri) in reviewers" :key="rv" class="summary-row">
                <span class="summary-reviewer">{{ rv }}</span>
                <span class="summary-count">
                  {{ Object.values(assignments).filter(v => v === rv).length }} folders
                </span>
              </div>
            </div>
            <div class="btn-row">
              <button @click="autoAssign" :disabled="assignLoading || !activeId" class="btn-assign">
                {{ assignLoading ? 'Assigning...' : 'Assign' }}
              </button>
            </div>
          </div>

          <!-- Right: Thumbnails -->
          <div class="panel-column">
            <h3 class="column-title">Thumbnails</h3>
            <div v-if="activeId" class="thumb-progress">
              <div class="progress-bar">
                <div
                  class="progress-fill"
                  :class="{ warm: prewarmCachedPct >= 80 }"
                  :style="{ width: prewarmCachedPct + '%' }"
                ></div>
              </div>
              <span class="progress-text">{{ prewarmCached }} / {{ prewarmTotal || '?' }}</span>
            </div>
            <div class="bin-row" :class="{ 'bin-row-dim': activeMode === 'plain' }">
              <span class="bin-label">MRC pre-Bin</span>
              <InfoTip>MRC reading binning factor. bin=1 reads full resolution. bin=2 (default) halves each dimension — good balance of speed and quality. Only applies to Relion modes; ignored in plain mode.</InfoTip>
              <span class="bin-opts">
                <label v-for="b in [1,2,4,8]" :key="b" :class="{ active: sessionBin === b }" class="bin-opt">
                  <input type="radio" v-model="sessionBin" :value="b" :disabled="!activeId || activeMode === 'plain'" /> {{ b }}
                </label>
              </span>
            </div>
            <div class="bin-row">
              <span class="bin-label">Thumbnail Size</span>
              <InfoTip>Output thumbnail width in pixels. 256 px (default) is suitable for most screens. 512 px gives higher resolution for detailed inspection.</InfoTip>
              <span class="bin-opts">
                <label :class="{ active: sessionWidth === 256 }" class="bin-opt">
                  <input type="radio" v-model="sessionWidth" :value="256" :disabled="!activeId" /> 256 px
                </label>
                <label :class="{ active: sessionWidth === 512 }" class="bin-opt">
                  <input type="radio" v-model="sessionWidth" :value="512" :disabled="!activeId" /> 512 px
                </label>
              </span>
            </div>
            <div class="btn-row">
              <button
                @click="prewarmRunning ? doStopPrewarm() : startPrewarm()"
                :disabled="!activeId"
                :class="prewarmRunning ? 'btn-prewarm-stop' : 'btn-prewarm'"
                title="Start / stop thumbnail generation"
              >{{ prewarmRunning ? 'Stop Build' : (binChanged || widthChanged) ? 'Re-Build Thumbnails' : 'Build Thumbnails' }}</button>
            </div>
          </div>
        </div>

        <div class="assign-actions">
          <button @click="startReviewing" :disabled="!activeId" class="btn-start">Start Reviewing &gt;</button>
        </div>
        <p v-if="error" class="error">{{ error }}</p>
        <p v-if="success" class="success">{{ success }}</p>
      </div>

      <div class="section-divider"></div>

      <!-- Recent sessions (bottom) -->
      <div v-if="sessions.length > 0" class="section">
        <h2>Recent sessions</h2>
        <ul class="session-list">
          <li
            v-for="s in sessions"
            :key="s.id"
            :class="['session-item', { active: s.id === activeId }]"
            @click="selectSession(s)"
          >
            <span class="session-label">{{ s.label }}</span>
            <span class="session-meta">
              <span class="session-mode-badge" :class="s.mode">{{ MODE_LABELS[s.mode] || s.mode }}</span>
              <span class="session-id">{{ s.id }}</span>
              <span class="session-root" :title="s.image_root">{{ s.image_root }}</span>
            </span>
            <button class="btn-delete" @click="openDelete(s, $event)" title="Delete session">&times;</button>
          </li>
        </ul>
      </div>
    </template>
  </div>

  <!-- Delete confirmation modal -->
  <Teleport to="body">
    <div v-if="deleteTarget" class="modal-overlay" @click.self="cancelDelete">
      <div class="modal-box">
        <h3>Delete Session</h3>
        <p>This will permanently delete the session and all its data. Type the session ID to confirm:</p>
        <p class="modal-id">{{ deleteTarget.id }}</p>
        <input
          v-model="deleteConfirmName"
          type="text"
          :placeholder="deleteTarget.id"
          class="modal-input"
          autofocus
          @keydown.enter="confirmDelete"
          @keydown.escape="cancelDelete"
        />
        <div class="modal-actions">
          <button @click="cancelDelete" class="btn-cancel">Cancel</button>
          <button
            @click="confirmDelete"
            :disabled="deleteConfirmName !== deleteTarget.id || deleting"
            class="btn-confirm"
          >
            {{ deleting ? 'Deleting...' : 'Delete' }}
          </button>
        </div>
        <p v-if="error" class="error">{{ error }}</p>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.session-page {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 40px 20px;
  gap: 12px;
}

h1 { color: #e0e0e0; margin: 0; }
h2 { color: #aaa; font-size: 14px; margin: 0 0 8px; }

.section { width: 100%; max-width: 640px; }

.session-list { list-style: none; margin: 0; padding: 0; }

.session-item {
  display: flex; justify-content: space-between; align-items: center;
  padding: 10px 14px; background: #1a1a2e;
  border: 1px solid #2a2a4a; border-radius: 6px;
  cursor: pointer; margin-bottom: 6px; transition: border-color 0.15s;
  gap: 8px;
}
.session-item:hover { border-color: #7799ff; }
.session-item.active { border-color: #4a4; }
.session-label { font-weight: 500; flex-shrink: 0; }
.session-meta { display: flex; flex-direction: column; align-items: flex-end; gap: 2px; min-width: 0; flex: 1; }
.session-id { font-size: 11px; color: #888; font-family: monospace; }
.session-root {
  font-size: 10px; color: #666;
  max-width: 560px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  direction: rtl; text-align: left;
}
.session-mode-badge {
  font-size: 9px;
  padding: 1px 5px;
  border-radius: 8px;
  background: #2a2a4a;
  color: #aaa;
}
.session-mode-badge.relion { background: #1a2a4a; color: #79f; }
.session-mode-badge.relion_exclude { background: #1a3a3a; color: #6cc; }
.session-mode-badge.plain  { background: #2a3a2a; color: #6a6; }

.section-divider {
  width: 100%;
  max-width: 640px;
  border-top: 1px solid #2a2a4a;
  margin: 0;
}

.new-session-section {
  background: #141428;
  border: 1px solid #2a2a4a;
  border-radius: 8px;
  padding: 16px;
}

form {
  display: grid;
  grid-template-columns: auto 18px 1fr;
  gap: 8px;
  align-items: center;
}

input {
  padding: 6px 12px; background: #1a1a2e; color: #e0e0e0;
  border: 1px solid #3a3a5c; border-radius: 4px; outline: none; font-size: 12px;
  line-height: 1.4; box-sizing: border-box;
}
input:focus { border-color: #7799ff; }
.input-path { flex: 1; min-width: 0; }
.input-label-inline { flex: 1; min-width: 0; }

.field-label {
  font-size: 12px; color: #aaa; white-space: nowrap;
}
.mode-select {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
  flex: 1;
}
.mode-select label {
  flex: 1;
  text-align: center;
  padding: 6px 0;
  font-size: 12px;
  color: #888;
  background: #1a1a2e;
  border: 1px solid #3a3a5c;
  border-radius: 4px;
  cursor: pointer;
  user-select: none;
}
.mode-select label.active {
  color: #e0e0e0;
  background: #2a2a4a;
  border-color: #7799ff;
}
.mode-select input { display: none; }

.btn-mode-detect {
  text-align: center;
  padding: 6px 0;
  font-size: 12px;
  line-height: 1.4;
  color: #adf;
  background: #2a3a5a;
  border: 1px solid #3a5a7a;
  border-radius: 4px;
  cursor: pointer;
  white-space: nowrap;
  box-sizing: border-box;
}
.btn-mode-detect:hover { background: #3a4a6a; color: #cdf; }

.info-placeholder { width: 18px; }

.control-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 4px;
  align-items: center;
}
/* Mode labels inside control-grid */
.control-grid label {
  text-align: center;
  padding: 6px 0;
  font-size: 12px;
  line-height: 1.4;
  color: #888;
  background: #1a1a2e;
  border: 1px solid #3a3a5c;
  border-radius: 4px;
  cursor: pointer;
  user-select: none;
  box-sizing: border-box;
}
.control-grid label.active {
  color: #e0e0e0;
  background: #2a2a4a;
  border-color: #7799ff;
}
.control-grid label input { display: none; }

.input-button-row {
  display: flex;
  gap: 4px;
  align-items: center;
}

.btn-browse {
  padding: 6px 14px;
  background: #2a3a5a;
  color: #adf;
  border: 1px solid #3a5a7a;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  white-space: nowrap;
  flex-shrink: 0;
}
.btn-browse:hover {
  background: #3a4a6a;
  color: #cdf;
}

.radio-group { display: flex; gap: 4px; }
.radio-group label {
  flex: 1;
  text-align: center;
  padding: 4px 0;
  font-size: 12px;
  color: #888;
  background: #1a1a2e;
  border: 1px solid #3a3a5c;
  border-radius: 4px;
  cursor: pointer;
  user-select: none;
}
.radio-group label.active {
  color: #e0e0e0;
  background: #2a2a4a;
  border-color: #7799ff;
}
.radio-group input { display: none; }

.label-dim { color: #555; }
.radio-group-dim { opacity: 0.4; pointer-events: none; }

.bin-label {
  font-size: 12px;
  color: #aaa;
  margin-right: 4px;
}

button {
  padding: 6px 16px; background: #3a3a5c; color: #e0e0e0;
  border: 1px solid #555; border-radius: 4px; cursor: pointer; font-size: 12px;
  line-height: 1.4; box-sizing: border-box;
}
button:hover { background: #4a4a7c; }
button:disabled { opacity: 0.5; cursor: default; }
form button[type="submit"] { min-width: 11em; }
.btn-start { background: #2a5a2a; border-color: #3a6a3a; }
.btn-start:hover { background: #3a6a3a; }

.error { color: #f66; font-size: 12px; margin-top: 8px; }

.field-error {
  grid-column: 1 / -1;
  color: #f66;
  font-size: 12px;
  margin: -4px 0 0;
}
.success { color: #6a6; font-size: 12px; margin-top: 4px; }
.loading { color: #999; padding: 20px; }

.session-panel {
  background: #16162a; border: 1px solid #2a2a4a; border-radius: 8px; padding: 12px;
}
.session-panel.inactive {
  opacity: 0.5;
  pointer-events: none;
}
.session-panel.inactive button,
.session-panel.inactive input {
  pointer-events: none;
}
.hint { color: #aaa; font-size: 12px; margin-bottom: 12px; }
.hint-dim { color: #555; font-style: italic; }

.dup-warning {
  color: #eb0;
  font-size: 12px;
  margin-bottom: 8px;
  padding: 6px 10px;
  background: #2a2a1a;
  border: 1px solid #6a6a2a;
  border-radius: 4px;
}

/* Two-column layout */
.panel-columns {
  display: flex; gap: 8px; margin-bottom: 8px;
}
.panel-column {
  flex: 1; min-width: 0;
  background: #111126; border-radius: 6px; padding: 10px;
  display: flex; flex-direction: column;
}
.column-title {
  font-size: 12px; color: #aaa;
  margin: 0 0 2px;
}
.column-hint {
  font-size: 10px; color: #aaa; font-style: italic;
  margin: 0 0 4px;
}

/* Reviewers column */
.assign-form {
  display: flex; flex-direction: column; gap: 8px; margin-bottom: 10px;
}
.assign-row {
  display: grid;
  grid-template-columns: 8em 18px 1fr;
  gap: 6px;
  align-items: center;
}
.assign-label {
  font-size: 12px; color: #aaa;
}
.num-input { width: 100%; box-sizing: border-box; padding: 6px 12px; font-size: 12px; line-height: 1.4; }
.weight-input { width: 100%; box-sizing: border-box; padding: 6px 12px; font-size: 12px; line-height: 1.4; }
.assign-summary { margin-top: 8px; }
.summary-row {
  display: flex; justify-content: space-between;
  padding: 3px 0; border-bottom: 1px solid #1e1e38;
}
.summary-reviewer { color: #aaa; font-size: 12px; }
.summary-count { color: #888; font-size: 11px; }

/* Thumbnails column */
.thumb-progress { margin-bottom: 10px; }
.progress-bar {
  height: 6px; background: #1a1a30; border-radius: 3px; overflow: hidden; margin-bottom: 4px;
}
.progress-fill {
  height: 100%; background: #c90; border-radius: 3px; transition: width 0.5s;
}
.progress-fill.warm { background: #6a6; }
.progress-text { font-size: 11px; color: #999; }
/* Bin row */
.bin-row {
  display: grid;
  grid-template-columns: 8em 18px 1fr;
  gap: 4px;
  align-items: center;
  margin-bottom: 10px;
}
.bin-row .bin-label { font-size: 12px; color: #aaa; white-space: nowrap; }
.bin-opts { display: flex; gap: 4px; }
.bin-row-dim { opacity: 0.4; }
.bin-row-dim .bin-label,
.bin-row-dim .bin-opts { pointer-events: none; }
.bin-opt {
  flex: 1;
  text-align: center;
  padding: 6px 0; font-size: 12px; line-height: 1.4; color: #888;
  background: #1a1a2e; border: 1px solid #3a3a5c; border-radius: 4px;
  cursor: pointer; user-select: none; box-sizing: border-box;
}
.bin-opt.active { color: #e0e0e0; background: #2a2a4a; border-color: #7799ff; }
.bin-opt input { display: none; }

/* Buttons */
.btn-row { margin-top: auto; }
.assign-actions { display: flex; gap: 8px; flex-wrap: wrap; justify-content: center; }
.btn-assign {
  background: #1a1a2e;
  color: #9cf;
  border: 1px solid #3a4a5a;
  padding: 6px 16px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  white-space: nowrap;
  width: 100%;
  line-height: 1.4;
  box-sizing: border-box;
}
.btn-assign:hover { background: #2a2a4a; color: #bdf; }
.btn-assign:disabled { opacity: 0.4; cursor: default; }
.btn-prewarm {
  background: #1a1a2e;
  color: #9cf;
  border: 1px solid #3a4a5a;
  padding: 6px 16px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  white-space: nowrap;
  width: 100%;
  line-height: 1.4;
  box-sizing: border-box;
}
.btn-prewarm:hover { background: #2a2a4a; color: #bdf; }
.btn-prewarm:disabled { opacity: 0.4; cursor: default; }
.btn-prewarm-stop {
  background: #2a1a1a;
  color: #faa;
  border: 1px solid #5a2a2a;
  padding: 6px 16px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  white-space: nowrap;
  width: 100%;
  line-height: 1.4;
  box-sizing: border-box;
}
.btn-prewarm-stop:hover { background: #3a1a1a; color: #fbb; }
.btn-prewarm-stop:disabled { opacity: 0.4; cursor: default; }

/* Duplicate notice */
.duplicate-notice {
  background: #2a2a1a;
  border: 1px solid #6a6a2a;
  border-radius: 6px;
  padding: 12px 16px;
  margin-top: 8px;
}
.duplicate-notice p {
  color: #cc8;
  font-size: 13px;
  margin: 0 0 4px;
}
.dup-name {
  color: #ff0 !important;
  font-family: monospace;
  font-size: 13px !important;
}
.dup-actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}
.btn-force {
  background: #5a3a1a;
  color: #fa8;
  border-color: #7a5a2a;
}
.btn-force:hover {
  background: #6a4a2a;
}

/* Delete button */
.btn-delete {
  background: none;
  border: none;
  color: #555;
  font-size: 18px;
  cursor: pointer;
  padding: 0 4px;
  line-height: 1;
  flex-shrink: 0;
  opacity: 0;
}
.session-item:hover .btn-delete {
  opacity: 1;
}
.btn-delete:hover {
  color: #f44;
  background: none;
}

/* Modal */
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0,0,0,0.6);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}
.modal-box {
  background: #1a1a2e;
  border: 1px solid #3a3a5c;
  border-radius: 10px;
  padding: 24px;
  width: 400px;
  max-width: 90vw;
}
.modal-box h3 {
  color: #f66;
  margin: 0 0 12px;
  font-size: 16px;
}
.modal-box p {
  color: #999;
  font-size: 13px;
  margin: 0 0 12px;
  line-height: 1.5;
}
.modal-id {
  color: #ff0 !important;
  font-family: monospace;
  font-size: 14px !important;
  padding: 4px 8px;
  background: #0d0d1a;
  border-radius: 4px;
  text-align: center;
  user-select: all;
}
.modal-input {
  width: 100%;
  padding: 8px 12px;
  font-size: 14px;
  background: #0d0d1a;
  color: #e0e0e0;
  border: 1px solid #3a3a5c;
  border-radius: 4px;
  outline: none;
  margin-bottom: 16px;
  box-sizing: border-box;
}
.modal-input:focus {
  border-color: #f66;
}
.modal-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}
.btn-cancel {
  background: #2a2a4a;
  color: #ccc;
  border: 1px solid #3a3a5c;
}
.btn-cancel:hover {
  background: #3a3a5c;
}
.btn-confirm {
  background: #5a1a1a;
  color: #f88;
  border: 1px solid #7a2a2a;
}
.btn-confirm:hover {
  background: #6a2a2a;
}
.btn-confirm:disabled {
  opacity: 0.3;
  cursor: default;
}
.mismatch-box strong {
  color: #e0e0e0;
}
.mismatch-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
  margin-top: 8px;
}
.btn-primary {
  background: #4a6fa5;
  color: #fff;
  border: none;
  padding: 8px 16px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
}
.btn-primary:hover { background: #5a7fb5; }
.btn-secondary {
  background: #2a2a4a;
  color: #ccc;
  border: 1px solid #3a3a5c;
  padding: 8px 16px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
}
.btn-secondary:hover { background: #3a3a5a; }
</style>
