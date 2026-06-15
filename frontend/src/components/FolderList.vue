<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useFoldersStore } from '../stores/folders'
import { usePreferencesStore } from '../stores/preferences'

const emit = defineEmits<{
  'scroll-to': [name: string]
  refresh: []
}>()

const folders = useFoldersStore()
const prefs = usePreferencesStore()
const filter = ref('')

const isRelion = computed(() =>
  folders.folders.length > 0 && folders.folders[0].source_type === 'star'
)

const filtered = computed(() => {
  const q = filter.value.toLowerCase()
  const src = folders.sortedFolders
  if (!q) return src
  return src.filter(f => f.name.toLowerCase().includes(q))
})

function scrollTo(name: string) {
  emit('scroll-to', name)
}

onMounted(() => {
  if (prefs.reviewerName && folders.folders.length === 0) {
    folders.loadFolders(prefs.reviewerName)
  }
})
</script>

<template>
  <div class="folder-list-panel">
    <div class="panel-header">
      <input
        v-model="filter"
        type="text"
        placeholder="Search..."
        class="search-input"
      />
      <div class="header-row">
        <div class="folder-count">{{ filtered.length }} / {{ folders.folders.length }}</div>
        <select v-model="folders.sortMode" class="sort-select">
          <option value="alpha">Alphabetical</option>
          <template v-if="isRelion">
            <option value="star">STAR order</option>
            <option value="position">Position group</option>
          </template>
          <option value="marks">Mark count</option>
        </select>
      </div>
    </div>
    <div v-if="folders.loading" class="loading">Loading...</div>
    <ul v-else class="folder-list">
      <li
        v-for="f in filtered"
        :key="f.name"
        :class="['folder-item', { active: folders.currentFolderName === f.name }]"
        @click="scrollTo(f.name)"
      >
        <span class="folder-name">{{ f.name }}</span>
        <span class="folder-meta">
          <span class="image-count">{{ f.image_count >= 0 ? f.image_count : '' }}</span>
          <span v-if="folders.markedCount(f.name) > 0" class="marked-badge">
            {{ folders.markedCount(f.name) }}
          </span>
        </span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.folder-list-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  overflow: hidden;
}

.panel-header {
  padding: 8px;
  flex-shrink: 0;
}

.search-input {
  width: 100%;
  padding: 6px 10px;
  font-size: 13px;
  background: #1e1e38;
  color: #e0e0e0;
  border: 1px solid #3a3a5c;
  border-radius: 4px;
  outline: none;
  box-sizing: border-box;
}
.search-input:focus {
  border-color: #7799ff;
}

.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 4px 0;
}
.folder-count {
  font-size: 11px;
  color: #777;
}
.sort-select {
  background: #2a2a4a;
  color: #ccc;
  border: 1px solid #3a3a5c;
  border-radius: 3px;
  padding: 1px 4px;
  font-size: 10px;
  cursor: pointer;
  outline: none;
  max-width: 110px;
}
.sort-select:focus {
  border-color: #7799ff;
}

.loading {
  padding: 16px;
  color: #999;
}

.folder-list {
  list-style: none;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  flex: 1;
}

.folder-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 7px 12px;
  cursor: pointer;
  border-bottom: 1px solid #1e1e38;
  transition: background 0.15s;
}
.folder-item:hover {
  background: #2a2a4a;
}
.folder-item.active {
  background: #1a2a3a;
  border-left: 3px solid #7799ff;
}

.folder-name {
  font-size: 13px;
  font-weight: 500;
}

.folder-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.image-count {
  font-size: 11px;
  color: #777;
}

.marked-badge {
  font-size: 10px;
  padding: 1px 5px;
  border-radius: 8px;
  background: #2a1a1a;
  color: #f66;
  min-width: 14px;
  text-align: center;
}
</style>
