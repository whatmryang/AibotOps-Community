import { onActivated, onBeforeUnmount, onDeactivated, ref } from 'vue'

// 只用于只读看板，保持原轮询间隔。切到其它页签后不再发起请求。
export function usePagePolling(load: () => Promise<void> | void, interval: number) {
  const refreshFailed = ref(false)
  let timer: number | undefined
  let active = false
  let pending = false
  let requested = false
  async function refresh() {
    if (!active || document.hidden) return
    if (pending) { requested = true; return }
    pending = true
    try {
      await load()
      refreshFailed.value = false
    } catch {
      refreshFailed.value = true
    } finally {
      pending = false
      if (requested) { requested = false; void refresh() }
    }
  }
  function stop() {
    active = false
    requested = false
    window.clearInterval(timer)
    document.removeEventListener('visibilitychange', refresh)
  }
  onActivated(() => {
    active = true
    void refresh()
    timer = window.setInterval(() => { if (!pending) void refresh() }, interval)
    document.addEventListener('visibilitychange', refresh)
  })
  onDeactivated(stop)
  onBeforeUnmount(stop)
  return { refreshFailed, refresh }
}
