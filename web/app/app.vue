<script setup lang="ts">
useHead({
  htmlAttrs: { lang: 'en', class: 'dark' },
  bodyAttrs: {
    class: 'color-blue theme-mono overscroll-none antialiased bg-background text-foreground',
  },
  link: [
    { rel: 'preconnect', href: 'https://fonts.googleapis.com' },
    { rel: 'preconnect', href: 'https://fonts.gstatic.com', crossorigin: '' },
    {
      rel: 'stylesheet',
      href: 'https://fonts.googleapis.com/css2?family=Geist+Mono:wght@300..800&display=swap',
    },
  ],
})
</script>

<template>
  <NuxtLayout>
    <NuxtPage />
  </NuxtLayout>
</template>
