import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

export const useSelectionStore = defineStore('selection', () => {
  const marked = ref<Set<string>>(new Set())

  const markedList = computed(() => Array.from(marked.value).sort())

  function isMarked(filename: string): boolean {
    return marked.value.has(filename)
  }

  function add(filenames: string[]) {
    const next = new Set(marked.value)
    for (const f of filenames) next.add(f)
    marked.value = next
  }

  function remove(filenames: string[]) {
    const next = new Set(marked.value)
    for (const f of filenames) next.delete(f)
    marked.value = next
  }

  function toggle(filename: string) {
    const next = new Set(marked.value)
    if (next.has(filename)) next.delete(filename)
    else next.add(filename)
    marked.value = next
  }

  function set(filenames: string[]) {
    marked.value = new Set(filenames)
  }

  function clear() {
    marked.value = new Set()
  }

  return { marked, markedList, isMarked, add, remove, toggle, set, clear }
})
