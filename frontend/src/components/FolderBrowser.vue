<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { browseDirectory } from '../api'
import type { BrowseEntry } from '../types'

const props = defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  selected: [path: string]
}>()

const entries = ref<BrowseEntry[]>([])
const currentPath = ref('')
const parentPath = ref('')
const loading = ref(false)
const error = ref('')
const autoEntered = ref(false)

const breadcrumbs = computed(() => {
  if (!currentPath.value) return []
  const parts = currentPath.value.split('/').filter(Boolean)
  const crumbs: { name: string; path: string }[] = []
  let built = ''
  for (const part of parts) {
    built += '/' + part
    crumbs.push({ name: part, path: built })
  }
  return crumbs
})

async function fetchEntries(path?: string) {
  loading.value = true
  error.value = ''
  try {
    const res = await browseDirectory(path)
    entries.value = res.entries
    parentPath.value = res.parent
    // Auto-enter on first open if only one root entry
    if (!path && res.entries.length === 1 && !autoEntered.value) {
      autoEntered.value = true
      navigateIn(res.entries[0].path)
      return
    }
    currentPath.value = path || ''
  } catch (e: any) {
    error.value = e.message || 'Failed to browse'
    entries.value = []
  } finally {
    loading.value = false
  }
}

function navigateIn(dirPath: string) {
  fetchEntries(dirPath)
}

function navigateTo(dirPath: string) {
  fetchEntries(dirPath)
}

function select() {
  if (!currentPath.value) return
  emit('selected', currentPath.value)
  emit('update:modelValue', false)
}

function close() {
  emit('update:modelValue', false)
}

watch(() => props.modelValue, (val) => {
  if (val) {
    currentPath.value = ''
    parentPath.value = ''
    entries.value = []
    error.value = ''
    autoEntered.value = false
    fetchEntries()
  }
})
</script>

<template>
  <Teleport to="body">
    <div v-if="props.modelValue" class="modal-overlay" @click.self="close">
      <div class="modal-box browse-modal">
        <h3>Browse Folder</h3>

        <p v-if="error" class="error">{{ error }}</p>

        <div v-if="loading" class="browse-loading">Loading...</div>

        <!-- Breadcrumb -->
        <div v-if="!loading && currentPath" class="breadcrumb">
          <span class="crumb-root" @click="navigateTo('')">Browse Top</span>
          <template v-for="c in breadcrumbs" :key="c.path">
            <span class="crumb-sep">/</span>
            <span class="crumb-seg" @click="navigateTo(c.path)">{{ c.name }}</span>
          </template>
        </div>
        <div v-else-if="!loading && !currentPath" class="breadcrumb">
          <span class="crumb-root crumb-active">Browse Top</span>
        </div>

        <!-- Directory entries -->
        <ul v-if="!loading" class="dir-list">
          <li
            v-if="currentPath"
            class="dir-entry dir-parent"
            @click="navigateIn(parentPath || '')"
          >
            <span class="dir-icon">&#8592;</span>
            <span class="dir-name">..</span>
          </li>
          <li
            v-for="entry in entries"
            :key="entry.path"
            class="dir-entry"
            @click="navigateIn(entry.path)"
          >
            <span class="dir-icon">&#128193;</span>
            <span class="dir-name">{{ entry.name }}</span>
          </li>
        </ul>

        <p v-if="!loading && entries.length === 0 && !error && currentPath" class="empty-hint">
          No subdirectories found
        </p>

        <!-- Actions -->
        <div class="modal-actions">
          <button @click="close" class="btn-cancel">Cancel</button>
          <button @click="select" :disabled="!currentPath" class="btn-confirm">
            Select this directory
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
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
  max-width: 90vw;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.browse-modal {
  width: 560px;
}
.browse-modal h3 {
  color: #ccc;
  margin: 0;
  font-size: 16px;
}

.error { color: #f66; font-size: 12px; margin: 0; }
.browse-loading { color: #999; text-align: center; padding: 16px 0; }
.empty-hint { color: #666; font-style: italic; font-size: 12px; margin: 0; }

.breadcrumb {
  display: flex;
  align-items: center;
  gap: 0;
  font-size: 12px;
  color: #888;
  flex-wrap: wrap;
  padding: 6px 10px;
  background: #111126;
  border-radius: 4px;
  min-height: 24px;
}
.crumb-root {
  color: #7799ff;
  cursor: pointer;
}
.crumb-root:hover { color: #99bbff; }
.crumb-active { color: #aaa; cursor: default; }
.crumb-sep { color: #555; margin: 0 4px; }
.crumb-seg {
  color: #9cf;
  cursor: pointer;
}
.crumb-seg:hover { color: #bdf; }

.dir-list {
  list-style: none;
  margin: 0;
  padding: 0;
  max-height: 300px;
  overflow-y: auto;
  border: 1px solid #2a2a4a;
  border-radius: 4px;
}
.dir-entry {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  cursor: pointer;
  border-bottom: 1px solid #1e1e38;
  font-size: 13px;
  color: #ccc;
}
.dir-entry:last-child { border-bottom: none; }
.dir-entry:hover { background: #24244a; }
.dir-parent { color: #888; }
.dir-parent:hover { color: #ccc; }
.dir-icon { font-size: 14px; flex-shrink: 0; }
.dir-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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
  padding: 8px 16px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
}
.btn-cancel:hover { background: #3a3a5c; }
.btn-confirm {
  background: #2a4a5a;
  color: #adf;
  border: 1px solid #3a5a7a;
  padding: 8px 16px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
}
.btn-confirm:hover { background: #3a5a6a; }
.btn-confirm:disabled { opacity: 0.4; cursor: default; }
</style>
