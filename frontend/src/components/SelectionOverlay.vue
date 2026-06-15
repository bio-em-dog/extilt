<script setup lang="ts">
defineProps<{
  rect: { left: number; top: number; width: number; height: number }
  visible: boolean
  mode?: 'select' | 'deselect'
}>()
</script>

<template>
  <div
    v-if="visible && rect.width > 0 && rect.height > 0"
    :class="['selection-overlay', mode === 'deselect' ? 'deselect' : 'select']"
    :style="{
      left: rect.left + 'px',
      top: rect.top + 'px',
      width: rect.width + 'px',
      height: rect.height + 'px',
    }"
  />
</template>

<style scoped>
.selection-overlay {
  position: fixed;
  pointer-events: none;
  z-index: 9999;
}
.selection-overlay.select {
  background: rgba(255, 80, 80, 0.15);
  border: 1px solid rgba(255, 100, 100, 0.7);
}
.selection-overlay.deselect {
  background: rgba(68, 136, 255, 0.12);
  border: 1px solid rgba(68, 136, 255, 0.6);
}
</style>
