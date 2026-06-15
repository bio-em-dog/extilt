import { ref, onUnmounted } from 'vue'

export function useZoom(options: {
  defaultSize?: number
  presets?: number[]
} = {}) {
  const presets = options.presets ?? [64, 96, 128, 192, 256, 384, 512, 768]
  const defaultSize = options.defaultSize ?? 256
  const minSize = presets[0]
  const maxSize = presets[presets.length - 1]

  const thumbSize = ref(defaultSize)

  let containerEl: HTMLElement | null = null

  function onWheel(e: WheelEvent) {
    if (!e.ctrlKey && !e.metaKey) return
    e.preventDefault()

    const factor = e.deltaY > 0 ? 0.9 : 1.1
    thumbSize.value = Math.max(minSize, Math.min(maxSize, Math.round(thumbSize.value * factor)))
  }

  function zoomIn() {
    const next = presets.find(p => p > thumbSize.value)
    if (next) thumbSize.value = next
  }

  function zoomOut() {
    const rev = [...presets].reverse()
    const prev = rev.find(p => p < thumbSize.value)
    if (prev) thumbSize.value = prev
  }

  function resetZoom() {
    thumbSize.value = defaultSize
  }

  function attach(el: HTMLElement) {
    containerEl = el
    el.addEventListener('wheel', onWheel, { passive: false })
  }

  function detach() {
    if (containerEl) {
      containerEl.removeEventListener('wheel', onWheel)
    }
    containerEl = null
  }

  onUnmounted(detach)

  return { thumbSize, zoomIn, zoomOut, resetZoom, attach, detach }
}
