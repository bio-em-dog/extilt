import { defineStore } from 'pinia'
import { ref, watch } from 'vue'

export interface ShortcutBindings {
  deselectModifier: string
  zoomIn: string
  zoomOut: string
  nextFolder: string
  undo: string
}

const defaults: ShortcutBindings = {
  deselectModifier: 'Control',
  zoomIn: '+',
  zoomOut: '-',
  nextFolder: 'n',
  undo: 'z',
}

export const usePreferencesStore = defineStore('preferences', () => {
  const reviewerName = ref(localStorage.getItem('reviewerName') || '')
  const enhanceMode = ref<'default' | 'enhanced'>(
    (localStorage.getItem('enhanceMode') as 'default' | 'enhanced') || 'default'
  )
  const shortcuts = ref<ShortcutBindings>({ ...defaults })

  watch(reviewerName, (v) => localStorage.setItem('reviewerName', v))
  watch(enhanceMode, (v) => localStorage.setItem('enhanceMode', v))

  function setReviewerName(name: string) {
    reviewerName.value = name
  }

  function toggleEnhance() {
    enhanceMode.value = enhanceMode.value === 'default' ? 'enhanced' : 'default'
  }

  return {
    reviewerName, enhanceMode, shortcuts,
    setReviewerName, toggleEnhance,
  }
})
