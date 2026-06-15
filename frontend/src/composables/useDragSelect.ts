import { ref, shallowRef, onUnmounted } from 'vue'

export interface DragSelectOptions {
  deselectKey?: string
  onSelect?: (filenames: string[], mode: 'select' | 'deselect') => void
}

export function useDragSelect(options: DragSelectOptions = {}) {
  const deselectKey = options.deselectKey || 'Control'
  const selecting = ref(false)
  const selectRect = ref({ left: 0, top: 0, width: 0, height: 0 })
  const selectMode = ref<'select' | 'deselect'>('select')
  const dragHovering = ref<Set<string>>(new Set())

  let containerEl: HTMLElement | null = null
  let startX = 0
  let startY = 0
  let hasMoved = false
  let startThumbGrid: HTMLElement | null = null
  let mouseMoveHandler: ((e: MouseEvent) => void) | null = null
  let mouseUpHandler: ((e: MouseEvent) => void) | null = null

  function clearDragHovering() {
    dragHovering.value = new Set()
  }

  function computeHits() {
    const scope = startThumbGrid || containerEl
    const thumbs = scope?.querySelectorAll('[data-filename]') || []
    const selRect = {
      left: selectRect.value.left,
      top: selectRect.value.top,
      right: selectRect.value.left + selectRect.value.width,
      bottom: selectRect.value.top + selectRect.value.height,
    }
    const hits = new Set<string>()
    for (const thumb of thumbs) {
      const rect = thumb.getBoundingClientRect()
      if (
        rect.left < selRect.right &&
        rect.right > selRect.left &&
        rect.top < selRect.bottom &&
        rect.bottom > selRect.top
      ) {
        hits.add((thumb as HTMLElement).dataset.filename!)
      }
    }
    return hits
  }

  function onMouseDown(e: MouseEvent) {
    if (e.button !== 0) return

    const target = e.target as HTMLElement
    const thumb = target.closest('[data-filename]') as HTMLElement | null

    selectMode.value = e.ctrlKey || e.metaKey ? 'deselect' : 'select'
    startThumbGrid = thumb?.closest('.thumb-grid') as HTMLElement | null

    if (thumb) {
      const filename = thumb.dataset.filename!
      if (options.onSelect) {
        options.onSelect([filename], selectMode.value)
      }
    }

    startX = e.clientX
    startY = e.clientY
    hasMoved = false
    selecting.value = true
    selectRect.value = { left: startX, top: startY, width: 0, height: 0 }

    mouseMoveHandler = onMouseMove
    mouseUpHandler = onMouseUp
    document.addEventListener('mousemove', mouseMoveHandler)
    document.addEventListener('mouseup', mouseUpHandler)

    e.preventDefault()
  }

  function onMouseMove(e: MouseEvent) {
    const dx = Math.abs(e.clientX - startX)
    const dy = Math.abs(e.clientY - startY)
    if (dx > 3 || dy > 3) {
      hasMoved = true
    }
    if (!hasMoved) return

    const x = Math.min(startX, e.clientX)
    const y = Math.min(startY, e.clientY)
    const w = Math.abs(e.clientX - startX)
    const h = Math.abs(e.clientY - startY)
    selectRect.value = { left: x, top: y, width: w, height: h }

    // Update which thumbnails are under the drag rectangle in real-time
    const next = computeHits()
    if (next.size !== dragHovering.value.size || [...next].some(f => !dragHovering.value.has(f))) {
      dragHovering.value = next
    }
  }

  function onMouseUp(_e: MouseEvent) {
    if (mouseMoveHandler) document.removeEventListener('mousemove', mouseMoveHandler)
    if (mouseUpHandler) document.removeEventListener('mouseup', mouseUpHandler)
    mouseMoveHandler = null
    mouseUpHandler = null

    if (!selecting.value) return
    selecting.value = false

    if (!hasMoved) {
      selectRect.value = { left: 0, top: 0, width: 0, height: 0 }
      startThumbGrid = null
      clearDragHovering()
      return
    }

    const hitFilenames = [...computeHits()]

    if (hitFilenames.length > 0 && options.onSelect) {
      options.onSelect(hitFilenames, selectMode.value)
    }

    selectRect.value = { left: 0, top: 0, width: 0, height: 0 }
    startThumbGrid = null
    clearDragHovering()
  }

  function attach(el: HTMLElement) {
    detach()
    containerEl = el
    el.addEventListener('mousedown', onMouseDown)
  }

  function detach() {
    if (containerEl) {
      containerEl.removeEventListener('mousedown', onMouseDown)
    }
    if (mouseMoveHandler) {
      document.removeEventListener('mousemove', mouseMoveHandler)
      mouseMoveHandler = null
    }
    if (mouseUpHandler) {
      document.removeEventListener('mouseup', mouseUpHandler)
      mouseUpHandler = null
    }
    containerEl = null
    clearDragHovering()
  }

  onUnmounted(detach)

  return { selecting, selectRect, selectMode, dragHovering, attach, detach }
}
