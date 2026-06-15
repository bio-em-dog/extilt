<script setup lang="ts">
import { ref } from 'vue'
import { usePreferencesStore } from './stores/preferences'
import { useFoldersStore } from './stores/folders'
import { fetchSessionReviewers } from './api'
import SessionSelect from './components/SessionSelect.vue'
import MainView from './components/MainView.vue'

const prefs = usePreferencesStore()
const folders = useFoldersStore()

const step = ref<'session' | 'main'>('session')
const sessionReviewers = ref<string[]>([])

async function loadReviewers() {
  try {
    const result = await fetchSessionReviewers()
    sessionReviewers.value = result.reviewers
  } catch {
    sessionReviewers.value = []
  }
}

function switchReviewer(name: string) {
  prefs.setReviewerName(name)
  folders.loadFolders(name)
}

async function onSessionProceed() {
  await loadReviewers()
  if (sessionReviewers.value.length > 0) {
    if (!sessionReviewers.value.includes(prefs.reviewerName)) {
      switchReviewer(sessionReviewers.value[0])
    }
  } else {
    prefs.setReviewerName('default')
  }
  step.value = 'main'
}
</script>

<template>
  <div id="app-shell">
    <header v-if="step === 'main'">
      <div class="header-left">
        <h1>ExTilt</h1>
        <select
          v-if="sessionReviewers.length > 0"
          :value="prefs.reviewerName"
          @change="switchReviewer(($event.target as HTMLSelectElement).value)"
          class="reviewer-select"
        >
          <option v-for="r in sessionReviewers" :key="r" :value="r">{{ r }}</option>
        </select>
        <span v-else class="reviewer-badge">{{ prefs.reviewerName }}</span>
      </div>
      <div class="header-right">
        <button @click="step = 'session'" class="btn-sessions">Sessions</button>
      </div>
    </header>

    <main v-if="step === 'main'">
      <MainView />
    </main>

    <SessionSelect v-else @proceed="onSessionProceed" />
  </div>
</template>

<style scoped>
#app-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 16px;
  background: #1a1a2e;
  color: #e0e0e0;
  border-bottom: 1px solid #333;
  flex-shrink: 0;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.header-left h1 {
  font-size: 18px;
  margin: 0;
}

.reviewer-badge {
  font-size: 12px;
  background: #3a3a5c;
  padding: 2px 8px;
  border-radius: 10px;
}

.reviewer-select {
  background: #3a3a5c;
  color: #e0e0e0;
  border: 1px solid #555;
  padding: 3px 8px;
  border-radius: 4px;
  font-size: 13px;
  cursor: pointer;
  outline: none;
}

.reviewer-select:focus {
  border-color: #7799ff;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.btn-sessions {
  background: #3a3a5c;
  color: #e0e0e0;
  border: 1px solid #555;
  padding: 4px 12px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
}

.btn-sessions:hover {
  background: #4a4a7c;
}

main {
  flex: 1;
  overflow: hidden;
  display: flex;
}
</style>
