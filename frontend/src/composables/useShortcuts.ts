import { onMounted, onUnmounted } from 'vue'

export interface ShortcutDef {
  key: string
  ctrl?: boolean
  shift?: boolean
  handler: () => void
  description?: string
}

export function useShortcuts(shortcuts: ShortcutDef[]) {
  function onKeyDown(e: KeyboardEvent) {
    // Don't trigger shortcuts when focused on input elements
    const tag = (e.target as HTMLElement).tagName
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return

    for (const s of shortcuts) {
      const keyMatch = e.key.toLowerCase() === s.key.toLowerCase()
      const ctrlMatch = !!s.ctrl === (e.ctrlKey || e.metaKey)
      const shiftMatch = !!s.shift === e.shiftKey

      if (keyMatch && ctrlMatch && shiftMatch) {
        e.preventDefault()
        s.handler()
        return
      }
    }
  }

  onMounted(() => window.addEventListener('keydown', onKeyDown))
  onUnmounted(() => window.removeEventListener('keydown', onKeyDown))
}
