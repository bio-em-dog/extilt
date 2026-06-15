<script setup lang="ts">
import { ref, onMounted, nextTick } from 'vue'
import { useFoldersStore } from '../stores/folders'
import { usePreferencesStore } from '../stores/preferences'
import { thumbnailUrl } from '../api'
import FolderList from './FolderList.vue'
import ImageStream from './ImageStream.vue'

const folders = useFoldersStore()
const prefs = usePreferencesStore()

onMounted(() => {
  if (prefs.reviewerName) {
    folders.loadFolders(prefs.reviewerName)
  }
})

async function scrollToFolder(name: string) {
  // 1) Ensure image metadata is loaded so the thumb-grid has DOM elements.
  await folders.ensureFolderImages(name)

  // 2) Preload the first handful of actual thumbnail images.  This stabilises
  //    the layout *before* the scroll animation runs, avoiding the "missing
  //    the target" problem caused by lazy images loading mid-flight.
  const imgs = folders.imagesForFolder(name)
  const preloadBatch = imgs.slice(0, 6)
  if (preloadBatch.length > 0) {
    await Promise.allSettled(
      preloadBatch.map(img =>
        new Promise<void>(resolve => {
          const image = new Image()
          image.onload = () => resolve()
          image.onerror = () => resolve()
          image.src = thumbnailUrl(
            name,
            img.name,
            0,
            img.path.startsWith('/') ? img.path : undefined,
          )
        })
      )
    )
  }

  await nextTick()
  const el = document.getElementById('folder-' + name)
  if (!el) return

  el.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function refreshFolders() {
  folders.loadFolders(prefs.reviewerName)
}
</script>

<template>
  <div class="main-view">
    <div class="sidebar">
      <FolderList @scroll-to="scrollToFolder" @refresh="refreshFolders" />
    </div>
    <div class="main-panel">
      <ImageStream />
    </div>
  </div>
</template>

<style scoped>
.main-view {
  display: flex;
  height: calc(100vh - 49px);
  width: 100%;
}

.sidebar {
  width: 260px;
  min-width: 200px;
  background: #16162a;
  border-right: 1px solid #2a2a4a;
  display: flex;
  flex-direction: column;
}

.main-panel {
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
</style>
