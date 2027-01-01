<template>
  <button type="button" class="language-toggle" data-language-switch
    :aria-label="locale==='en'?'切换到中文':'Switch to English'" :title="locale==='en'?'简体中文':'English'"
    :lang="locale==='en'?'zh-CN':'en'" @click.stop="chooseLanguage(locale==='en'?'zh-CN':'en')">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><circle cx="12" cy="12" r="9.5"/><ellipse cx="12" cy="12" rx="4.2" ry="9.5"/><path d="M3 9h18M3 15h18"/></svg>
    <span>{{locale==='en'?'中文':'EN'}}</span>
  </button>
</template>
<script setup lang="ts">
import {locale,chooseLanguage} from '../language'
</script>
<style scoped>
button.language-toggle[data-language-switch]{display:inline-flex;gap:5px;align-items:center;justify-content:center;flex:none;padding:0 7px;height:32px;white-space:nowrap;border-radius:7px;font-size:12px;font-weight:600;cursor:pointer;line-height:1;min-width:44px;background:transparent;color:var(--text-dim,#43556c);border:1px solid var(--border,#d9e3ef);box-shadow:none}
button.language-toggle[data-language-switch]:hover{background:var(--panel,#fff);color:var(--primary,#2462db)}
button.language-toggle[data-language-switch]:focus-visible{outline:2px solid #4588f0;outline-offset:2px}
.auth-wrap button.language-toggle[data-language-switch]{position:absolute;top:16px;right:18px;z-index:4;background:#fff;color:#23405f}
@media(max-width:620px){.topbar .language-toggle svg{display:none}.topbar button.language-toggle[data-language-switch]{padding:0 4px;min-width:32px;height:30px}.auth-wrap button.language-toggle[data-language-switch]{top:10px;right:12px}}
</style>
