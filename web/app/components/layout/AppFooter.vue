<script setup lang="ts">
const year = new Date().getFullYear()

const columns = [
  {
    title: 'Product',
    links: [
      { label: 'Detect', href: '#detect' },
      { label: 'How it works', href: '#how-it-works' },
      { label: 'Why fail closed', href: '#features' },
      { label: 'FAQ', href: '#faq' },
    ],
  },
  {
    title: 'API',
    links: [
      { label: 'Image detection', href: '#api' },
      { label: 'Video detection', href: '#api' },
      { label: 'Health', href: '#api' },
      { label: 'OpenAPI', href: '/docs' },
    ],
  },
  {
    title: 'Self-host',
    links: [
      { label: 'Docker', href: '#deploy' },
      { label: 'OpenRouter key', href: '#detect' },
      { label: 'GitHub', href: 'https://github.com/saihhold-zhao/genveil' },
      { label: 'MIT license', href: 'https://github.com/saihhold-zhao/genveil/blob/main/LICENSE' },
    ],
  },
]

const columnLinkClass =
  'text-xs text-muted-foreground underline-offset-2 hover:text-foreground hover:underline'
</script>

<template>
  <footer class="border-border bg-background mt-auto border-t font-mono">
    <div class="mx-auto flex w-full max-w-5xl flex-col gap-10 px-4 py-10 sm:px-6">
      <div
        class="flex w-full flex-col items-center gap-6 text-center sm:flex-row sm:flex-wrap sm:items-start sm:justify-between sm:gap-x-8 sm:gap-y-6 sm:text-left"
      >
        <nav v-for="column in columns" :key="column.title" class="w-full sm:w-auto">
          <h2 class="text-foreground text-[11px] tracking-wide uppercase">{{ column.title }}</h2>
          <ul class="mt-3 flex flex-col gap-2">
            <li v-for="link in column.links" :key="link.label">
              <a :href="link.href" :class="columnLinkClass">{{ link.label }}</a>
            </li>
          </ul>
        </nav>
      </div>

      <div class="flex w-full flex-wrap items-center justify-center gap-x-8 gap-y-3 text-center lg:justify-start lg:text-left">
        <a href="#detect" class="flex shrink-0 items-center gap-2" aria-label="Genveil home">
          <svg viewBox="0 0 32 32" class="text-primary size-7 shrink-0" aria-hidden="true">
            <rect x="1.5" y="1.5" width="29" height="29" fill="none" stroke="currentColor" stroke-width="2" />
            <rect x="5" y="5" width="5" height="5" fill="currentColor" />
            <rect x="22" y="5" width="5" height="5" fill="currentColor" />
            <rect x="5" y="22" width="5" height="5" fill="currentColor" />
            <rect x="22" y="22" width="5" height="5" fill="currentColor" />
          </svg>
          <span class="text-sm font-semibold tracking-tight">Genveil</span>
        </a>
        <p class="text-muted-foreground w-full min-w-0 text-xs leading-relaxed sm:text-sm lg:w-56 lg:max-w-56 lg:shrink-0">
          Self-hosted NSFW detection for images and video. Fail closed.
        </p>
        <p class="text-muted-foreground w-full min-w-0 text-[11px] leading-relaxed lg:w-auto lg:min-w-72 lg:flex-1 lg:basis-72">
          Locked to google/gemini-3.8-flash on OpenRouter. Bring your own API key.
        </p>
      </div>
    </div>
    <div class="border-border border-t">
      <nav
        class="text-muted-foreground mx-auto flex w-full max-w-5xl flex-wrap items-center justify-center gap-x-1.5 px-4 py-4 text-[11px] leading-relaxed sm:px-6"
        aria-label="Legal"
      >
        <span>© {{ year }} Genveil.</span>
        <span aria-hidden="true">|</span>
        <a href="https://github.com/saihhold-zhao/genveil/blob/main/LICENSE" class="hover:text-foreground hover:underline">MIT License</a>
        <span aria-hidden="true">|</span>
        <a href="/docs" class="hover:text-foreground hover:underline">OpenAPI</a>
        <span aria-hidden="true">|</span>
        <a href="https://github.com/saihhold-zhao/genveil" class="hover:text-foreground hover:underline">GitHub</a>
      </nav>
    </div>
  </footer>
</template>
