<template>
  <div class="auth-wrap">
    <LanguageToggle/>
    <div class="auth-shell">
    <section class="intro">
      <div class="brand">
        <img v-if="brand.name === 'AibotOps'" class="brand-logo" src="../logo-light.png" alt="logo">
        <span v-else class="logo-icon">{{ brand.icon }}</span>
        <span class="wordmark">{{ brandPre }}<em v-if="brandEm">{{ brandEm }}</em></span>
      </div>
      <div class="tagline">
        <div>{{ brand.tagline.split('·')[0].trim() }}</div><p>{{ brand.tagline.split('·').slice(1).join('·').trim() }}</p>
      </div>

      <NetworkArt class="illustration"/>
    </section>
    <section class="auth-card">
      <div class="form-box">
      <h1 v-if="mode === 'login' || mode === 'register'">{{ mode === 'login' ? '登录控制台' : '注册账号' }}</h1>
      <!-- 登录 -->
      <form v-if="mode === 'login'" @submit.prevent="doLogin" class="form">
        <label>{{demo ? "体验账号" : "邮箱"}}
          <span class="field"><UiIcon name="mail"/><input v-model="loginForm.email" :type="demo?'text':'email'" :placeholder="demo?'请输入账号':'请输入邮箱地址'"  autocomplete="username" required /></span>
        </label>
        <label>密码
          <span class="field"><UiIcon name="lock"/><input v-model="loginForm.password" :type="reveal?'text':'password'" autocomplete="current-password" placeholder="请输入密码" required /><button class="reveal" type="button" @click="reveal=!reveal" :aria-label="reveal?'隐藏密码':'显示密码'"><UiIcon :name="reveal?'eyeoff':'eye'"/></button></span>
        </label>
        <button class="primary full" type="submit" :disabled="busy">{{ busy ? '登录中…' : '登录' }}</button>
        <div v-if="demo" class="switch dim demo-login">
          <b>社区版体验 R34 · 只读样例</b>
          <div>账号 {{ sampleAccount }}　密码 {{ samplePassword }}</div>
          <button type="button" class="link" @click="loginForm.email=sampleAccount;loginForm.password=samplePassword">一键填入</button>
        </div>
        <div v-else class="switch dim">还没有账号？<button type="button" class="link" @click="switchMode('register')">注册账号</button>
          <span v-if="showSsoHint" class="sso-hint">cnaibot 老用户可使用原密码登录</span>
        </div>
      </form>

      <!-- 注册 -->
      <form v-else-if="mode === 'register'" @submit.prevent="doRegister" class="form">
        <label>用户名
          <input v-model="regForm.username" placeholder="3-20 个字符" required minlength="3" maxlength="20" />
        </label>
        <label>邮箱
          <input v-model="regForm.email" type="email" placeholder="用于接收验证邮件" required />
        </label>
        <label>密码
          <input v-model="regForm.password" type="password" placeholder="至少 6 位" required minlength="6" />
        </label>
        <label>确认密码
          <input v-model="regForm.confirm_password" type="password" placeholder="再输一次" required />
        </label>
        <button class="primary full" type="submit" :disabled="busy">{{ busy ? '注册中…' : '注册' }}</button>
        <div class="switch dim">已有账号？<button type="button" class="link" @click="switchMode('login')">登录</button></div>
      </form>

      <!-- 注册成功：等待验证 -->
      <div v-else-if="mode === 'sent'" class="form sent">
        <UiIcon name="mail" :size="36"/>
        <h3>{{ emailSent ? '验证邮件已发送' : '验证邮件未送达' }}</h3>
        <p v-if="emailSent" class="dim">我们已向 <b>{{ sentEmail }}</b> 发送验证邮件，请点击邮件中的链接完成验证。</p>
        <p v-if="!emailSent" class="warn">邮件发送失败，可稍后重试：</p>
        <div class="row">
          <button @click="resend" :disabled="busy">重新发送</button>
          <button class="primary" @click="mode = 'login'">去登录</button>
        </div>
      </div>

      <!-- 邮箱验证结果 -->
      <div v-else-if="mode === 'verify'" class="form sent">
        <div :class="verifyOk ? 'ok-ico' : 'err-ico'">{{ verifyOk ? '✔' : '✘' }}</div>
        <h3>{{ verifyOk ? '邮箱验证成功' : '验证失败' }}</h3>
        <p class="dim">{{ verifyMsg }}</p>
        <button class="primary full" @click="mode = 'login'">去登录</button>
      </div>

      <div v-if="err" class="err-bar" role="alert">{{ err }}</div>
      <div class="pricing-link dim">
        <button type="button" class="link" @click="showPricing = true">版本对比与定价 <UiIcon name="arrow" :size="14" /></button>
      </div>
      </div>
    </section>
    </div>
    <PricingModal v-if="showPricing" @close="showPricing = false" />
  </div>
</template>

<script setup lang="ts">
import LanguageToggle from '../components/LanguageToggle.vue'
import { ref, onMounted } from 'vue'
import { login, register } from '../auth'
import { api } from '../api'
import { brand, fetchBrand, brandSplit } from '../brand'
import { computed } from 'vue'
import UiIcon from '../components/UiIcon.vue'
import NetworkArt from '../components/NetworkArt.vue'
import PricingModal from '../components/PricingModal.vue'

const showPricing = ref(false)
const reveal = ref(false)
function switchMode(next:'login'|'register'){
  err.value = ''
  reveal.value = false
  mode.value = next
}

const brandPre = computed(() => brandSplit(brand.name)[0])
const brandEm = computed(() => brandSplit(brand.name)[1])

const emit = defineEmits(['done'])

const mode = ref<'login' | 'register' | 'sent' | 'verify'>('login')
const busy = ref(false)
const err = ref('')
const showSsoHint = ref(true)
const sentEmail = ref('')
const emailSent = ref(true)
const verifyOk = ref(false)
const verifyMsg = ref('')

const demo=import.meta.env.MODE==='demo'
const sampleAccount=import.meta.env.VITE_PUBLIC_SAMPLE_ACCOUNT
const samplePassword=import.meta.env.VITE_PUBLIC_SAMPLE_PASSWORD
const loginForm = ref({ email: '', password: '' })
const regForm = ref({ username: '', email: '', password: '', confirm_password: '' })

async function doLogin() {
  busy.value = true; err.value = ''
  try {
    await login(loginForm.value.email, loginForm.value.password)
    emit('done')
  } catch (e: any) { err.value = e.message }
  finally { busy.value = false }
}

async function doRegister() {
  busy.value = true; err.value = ''
  try {
    const r = await register(regForm.value.username, regForm.value.email,
      regForm.value.password, regForm.value.confirm_password)
    if (r.is_first) {
      // 首个用户自动成为管理员且免邮件验证 → 直接回登录页
      loginForm.value.email = regForm.value.email
      loginForm.value.password = regForm.value.password
      mode.value = 'login'
      err.value = ''
      await doLogin()
      return
    }
    sentEmail.value = regForm.value.email
    emailSent.value = r.email_sent
    mode.value = 'sent'
  } catch (e: any) { err.value = e.message }
  finally { busy.value = false }
}

async function resend() {
  busy.value = true; err.value = ''
  try {
    await api.post('/api/auth/resend-verify', { email: sentEmail.value })
    emailSent.value = true
  } catch (e: any) { err.value = e.message }
  finally { busy.value = false }
}

onMounted(() => {
  fetchBrand().then(() => { document.title = brand.name })
  // 支持邮件里的验证链接 /#/verify?token=***
  if(demo)return
  const hash = location.hash
  const m = hash.match(/[?&]token=([^&]+)/)
  if (m) {
    mode.value = 'verify'
    api.post('/api/auth/verify', { token: decodeURIComponent(m[1]) })
      .then(r => { verifyOk.value = true; verifyMsg.value = r.message || '验证成功，请登录' })
      .catch((e: any) => { verifyOk.value = false; verifyMsg.value = e.message || '验证链接无效或已过期' })
  }
})
</script>

<style scoped>
.demo-login{line-height:1.9;background:#f3f7fc;padding:10px;border-radius:8px}.demo-login b{color:#385577}
.auth-wrap{height:100%;display:flex;overflow:auto;padding:36px;background:#f2f5fa}
.auth-shell{display:grid;grid-template-columns:1.05fr 1fr;max-width:1060px;width:100%;min-height:610px;flex:none;margin:auto;border-radius:21px;overflow:hidden;box-shadow:0 24px 75px #1f376015,0 3px 10px #1f376008;border:1px solid #dee5ef;background:white}
.intro{position:relative;isolation:isolate;background:radial-gradient(ellipse at 70% 80%,#103b91 0%,#102b5e 55%,#0e2042 100%);color:white;overflow:hidden;padding:46px 49px}
.brand{display:flex;gap:12px;align-items:center}
.brand-logo{width:44px;height:44px;filter:saturate(.6) brightness(1.58)}
.logo-icon{font-size:31px}
.wordmark{font:700 26px "Segoe UI",sans-serif;letter-spacing:-.7px;overflow-wrap:anywhere}
.wordmark em{color:#9ec5ff;font-style:normal}
.tagline{margin-top:43px;font-size:32px;font-weight:600;line-height:1.4;overflow-wrap:anywhere;position:relative;z-index:1}
.tagline p{font-size:17px;font-weight:400;color:#bcd1fb;margin-top:9px;letter-spacing:2px}
.illustration{position:absolute;width:110%;left:-5%;bottom:0;pointer-events:none;z-index:-1}
.auth-card{padding:44px 36px;display:grid;align-items:center;justify-items:center}
.form-box{width:min(100%,345px)}
h1{margin:0 0 33px;color:#152743;font-size:26px;letter-spacing:.4px;font-weight:650}
.form{display:flex;flex-direction:column;gap:21px}
.form label{display:flex;flex-direction:column;gap:8px;font-size:14px;color:#34465f;font-weight:500}
.form input{width:100%;height:45px;padding:0 13px;color:var(--text);font-weight:400;font-size:14px}
.field{display:flex;position:relative;align-items:center;color:#71839a}
.field>svg{position:absolute;left:14px;pointer-events:none}
.field input{padding:0 42px}
.reveal,.link{border:0;background:transparent;display:inline-flex;align-items:center;justify-content:center;gap:4px;padding:0;color:var(--neon)}
.reveal{position:absolute;width:40px;height:40px;right:3px;color:var(--text-dim)}
.link:hover{background:transparent;text-decoration:underline}
.full{width:100%;height:46px;font-size:15px;margin-top:5px;letter-spacing:1px}
.switch{font-size:13px;text-align:center}
.sso-hint{display:block;font-size:12.5px;margin-top:12px}
.pricing-link{border-top:1px solid var(--line);padding-top:20px;text-align:center;margin-top:26px}
.pricing-link .link{font-size:13px;color:var(--text-dim)}
.sent{text-align:center;align-items:center;word-break:break-word}
.sent .row{display:flex;gap:10px;justify-content:center}
.warn{color:var(--yellow)}
.ok-ico{color:var(--green)}
.err-ico{color:var(--red)}
.err-bar{margin-top:12px;color:var(--red);background:#fff1ef;border-radius:6px;font-size:13px;padding:9px 12px}
@media(max-width:1000px){.intro{padding:40px 33px}.auth-wrap{padding:22px}.tagline{font-size:28px}.illustration{width:125%;left:-12%}}
@media(max-width:760px){
 .auth-wrap{padding:14px;min-height:0}
 .auth-shell{max-width:440px;min-height:0;grid-template-columns:1fr;border-radius:15px}
 .intro{padding:25px 28px}
 .brand-logo{width:36px;height:36px}.wordmark{font-size:23px}.tagline{font-size:14px;margin-top:10px;font-weight:400}.tagline p{display:none}
 .illustration{width:212px;bottom:-31px;right:-35px;left:auto;opacity:.86}
 .auth-card{padding:28px 25px}.form{gap:16px}h1{font-size:22px;margin-bottom:22px}
 .pricing-link{padding-top:17px;margin-top:19px}
}
</style>
