<template>
  <Teleport to="body">
    <Transition name="ws-drawer">
      <div v-if="open" class="ws-drawer-mask" role="presentation" @click.self="onClose">
        <aside class="ws-drawer" :class="{ wide }" role="dialog" aria-modal="true" :aria-label="title">
          <header class="ws-drawer-head">
            <div class="ws-drawer-ht">
              <div class="ws-drawer-title">
                <slot name="badge" />
                <h3>{{ title }}</h3>
              </div>
              <div v-if="subtitle" class="ws-drawer-sub">{{ subtitle }}</div>
            </div>
            <button type="button" class="ws-drawer-x" aria-label="关闭" @click="onClose">×</button>
          </header>
          <div class="ws-drawer-body">
            <slot />
          </div>
          <footer v-if="$slots.footer" class="ws-drawer-foot">
            <slot name="footer" />
          </footer>
        </aside>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { watch, onBeforeUnmount } from 'vue'

const props = defineProps<{
  open: boolean
  title: string
  subtitle?: string
  wide?: boolean
}>()

const emit = defineEmits<{ (e: 'close'): void }>()

function onClose() {
  emit('close')
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && props.open) {
    e.stopPropagation()
    emit('close')
  }
}

watch(
  () => props.open,
  (val) => {
    if (val) window.addEventListener('keydown', onKeydown)
    else window.removeEventListener('keydown', onKeydown)
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
})
</script>
