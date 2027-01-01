import {languagePlugin} from './language'
import { createApp } from 'vue'
import App from './App.vue'
import './style.css'
import './console.css'

createApp(App).use(languagePlugin).mount('#app')
