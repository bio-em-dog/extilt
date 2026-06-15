<script setup lang="ts">
import { ref } from 'vue'

const open = ref(false)

function toggle() {
  open.value = !open.value
}

function close() {
  open.value = false
}
</script>

<template>
  <span class="info-tip">
    <button class="tip-btn" @click.stop="toggle" title="Help">?</button>
    <Transition name="fade">
      <div v-if="open" class="tip-popover" @click.stop>
        <button class="tip-close" @click="close">&times;</button>
        <slot />
      </div>
    </Transition>
  </span>
</template>

<style scoped>
.info-tip {
  position: relative;
  display: inline-flex;
}

.tip-btn {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: 1px solid #555;
  background: #2a2a4a;
  color: #999;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  line-height: 1;
  flex-shrink: 0;
}

.tip-btn:hover {
  background: #3a3a5c;
  color: #ccc;
  border-color: #7799ff;
}

.tip-popover {
  position: absolute;
  top: 26px;
  left: 50%;
  transform: translateX(-50%);
  background: #1e1e38;
  border: 1px solid #3a3a5c;
  border-radius: 6px;
  padding: 10px 28px 10px 10px;
  font-size: 12px;
  color: #ccc;
  line-height: 1.6;
  white-space: normal;
  width: 280px;
  z-index: 100;
  box-shadow: 0 4px 16px rgba(0,0,0,0.4);
}

.tip-close {
  position: absolute;
  top: 2px;
  right: 4px;
  background: none;
  border: none;
  color: #888;
  font-size: 16px;
  cursor: pointer;
  padding: 0 4px;
  line-height: 1;
}

.tip-close:hover {
  color: #ccc;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.15s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
