import tailwindcss from '@tailwindcss/vite'

export default defineNuxtConfig({
  compatibilityDate: '2026-12-05',
  devtools: { enabled: false },
  nitro: {
    prerender: {
      crawlLinks: false,
      routes: ['/'],
    },
  },
  css: ['~/assets/css/tailwind.css'],
  vite: {
    plugins: [tailwindcss()],
    server: {
      proxy: {
        '/v1': 'http://127.0.0.1:8000',
        '/health': 'http://127.0.0.1:8000',
        '/ready': 'http://127.0.0.1:8000',
        '/docs': 'http://127.0.0.1:8000',
        '/openapi.json': 'http://127.0.0.1:8000',
      },
    },
  },
  app: {
    head: {
      title: 'Genveil — Self-hosted NSFW detection',
      meta: [
        {
          name: 'description',
          content:
            'Self-hosted NSFW detection for images and video. Your OpenRouter key. Fail closed.',
        },
        { name: 'theme-color', content: '#0a0a0a' },
      ],
      link: [{ rel: 'icon', type: 'image/svg+xml', href: '/favicon.svg' }],
    },
  },
})
