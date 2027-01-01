<template>
  <svg viewBox="0 0 600 430" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
    <defs>
      <pattern id="ops-grid" width="78" height="42" patternUnits="userSpaceOnUse">
        <path d="M0 0L78 42M78 0L0 42" stroke="#669af6" stroke-opacity=".18" stroke-width=".8"/>
      </pattern>
      <linearGradient id="ops-top" x1="0" y1="0" x2=".9" y2=".85">
        <stop stop-color="#85c3ff"/><stop offset=".5" stop-color="#4278ef"/><stop offset="1" stop-color="#1c47ad"/>
      </linearGradient>
      <linearGradient id="ops-front" x2="1" y2=".6">
        <stop stop-color="#2959c2"/><stop offset="1" stop-color="#10245c"/>
      </linearGradient>
      <linearGradient id="ops-reflect">
        <stop stop-color="#58e5ff" stop-opacity=".18"/><stop offset="1" stop-color="#91dbff" stop-opacity=".68"/>
      </linearGradient>
      <radialGradient id="ops-glow">
        <stop stop-color="#2767f4" stop-opacity=".57"/><stop offset="1" stop-color="#326dff" stop-opacity="0"/>
      </radialGradient>
      <linearGradient id="ops-mask" x1="0" y1="0" x2="0" y2="1">
        <stop stop-color="#fff" stop-opacity="0"/><stop offset=".26" stop-color="white"/><stop offset="1" stop-color="#bbb"/>
      </linearGradient>
      <mask id="grid-mask"><rect width="600" height="430" fill="url(#ops-mask)"/></mask>
      <g id="ops-unit" stroke-linejoin="round">
        <path d="M-99 0 0 53 99 0V27L0 80 -99 27Z" fill="#102760" stroke="#689cff"/>
        <path d="M-99 0 0 53V80L-99 27Z" fill="url(#ops-front)" stroke="#79baff"/>
        <path d="M-99 0 0-53 99 0 0 53Z" fill="url(#ops-top)" stroke="#9acaff"/>
        <path d="M-89 0 0-47 89 0 0 47Z" fill="#102d82" stroke="#a1caff" stroke-opacity=".65"/>
        <path d="M-90 22 -8 66M7 66 90 22" stroke="#83a8ff" opacity=".5"/>
        <g transform="matrix(1 .535 0 1 -99 0)">
          <rect x="8" y="6" width="81" height="13" rx="2" fill="#091c51"/>
          <path v-for="i in 14" :key="i" :d="'M'+(8+i*4)+' 9v7'" stroke="#538cff" stroke-width="1.6"/>
          <circle cx="76" cy="12.5" r="2.4" fill="#8effef"/><circle cx="83" cy="12.5" r="2.3" fill="#7baeff"/>
        </g>
        <g transform="matrix(1 -.535 0 1 0 53)">
          <path d="M10 7h78M10 11h78M10 15h78M10 19h78" stroke="#4b7ad7" opacity=".65"/>
          <path d="M10 7h42" stroke="#83e4ff" stroke-width="1.6"/>
        </g>
      </g>
      <g id="ops-edge" stroke-linejoin="round">
        <path d="M-33 0 0 18 33 0V7L0 25 -33 7Z" fill="#102156" stroke="#487ee2"/>
        <path d="M-33 0 0-18 33 0 0 18Z" fill="#2653b8" stroke="#7eb4ff"/>
        <path d="M-23 -2 0 10 23 -2V3L0 15 -23 3Z" fill="#0f3189" stroke="#76b6ff"/>
        <path d="M-23 -2 0-14 23 -2 0 10Z" fill="url(#ops-top)" stroke="#9acfff"/>
        <path d="M0-6 8-2 0 2 -8-2Z" fill="#aeffff"/>
      </g>
    </defs>
    <ellipse cx="310" cy="226" rx="280" ry="204" fill="url(#ops-glow)"/>
    <g mask="url(#grid-mask)">
      <rect width="600" height="430" fill="url(#ops-grid)"/>
      <path d="M-10 93 116 161 179 127 350 219 459 160 609 241 M-6 283 102 225 232 295 294 262 408 323 628 205 M-30 380 190 262 290 315 394 260 530 333 614 288 M-20 182 159 278 17 355 M44 369 211 280 156 250 6 330 M542 389 332 276 448 214 635 314 M90 446 314 325 413 378 516 323 453 289 578 222"
        stroke="#548ffb" opacity=".64"/>
      <path d="M-8 220 107 158 233 226M-23 322 79 267 139 299 215 258M280 285 135 363 195 395 75 460M622 149 539 194 471 157 365 214M628 317 537 268 473 302 381 252M567 443 401 354 442 332 311 262" stroke="url(#ops-reflect)" stroke-width="1.5"/>
      <g v-for="(p,i) in [[107,158],[471,157],[79,267],[537,268],[135,363],[401,354]]" :key="i" :transform="'translate('+p.join(' ')+')'">
        <use href="#ops-edge"/>
        <path d="M0 -3V-51" stroke="#7bbaff" opacity=".65" stroke-dasharray="3 4"/>
        <circle cy="-51" r="3" fill="#93f4ff"/><circle cy="-51" r="7" stroke="#8adfff" opacity=".4"/>
      </g>
    </g>
    <g transform="translate(289 236)">
      <path v-for="j in 3" :key="j" d="M-121 0 0-65 121 0 0 65Z" :transform="'scale('+(1.04+j*.09)+')'" stroke="#649efb" :stroke-opacity=".94-j*.22"/>
      <path d="M-121 0 0 65 121 0V13L0 78 -121 13Z" fill="#0e2464" stroke="#5694f6"/>
      <path d="M-121 0 0-65 121 0 0 65Z" fill="#2148af" stroke="#a6c7ff"/>
      <path d="M-111 0 0-59 111 0 0 59Z" fill="#071e65" stroke="#79fbff" stroke-width="2"/>
      <use v-for="j in 3" :key="j" href="#ops-unit" :y="-27-(j-1)*37"/>
      <g transform="translate(0 -101)" stroke-linejoin="round">
        <path d="M-89 0 0-47 89 0 0 47Z" fill="url(#ops-top)" stroke="#bce0ff"/>
        <path v-for="i in 3" :key="i" d="M-65 0 0-35 65 0 0 35Z" :transform="'scale('+(i*.15+.47)+')'" stroke="#aae8ff" opacity=".85"/>
        <path d="M-36 0 0-19 36 0 0 19Z" fill="#234da9" stroke="#d2f9ff"/>
        <path d="M-25 0 0-13 25 0 0 13Z" fill="#b0faff"/>
      </g>
    </g>
  </svg>
</template>
