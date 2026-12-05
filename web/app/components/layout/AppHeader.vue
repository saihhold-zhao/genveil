<script setup lang="ts">
const links = [
  { label: 'Detect', id: 'detect' },
  { label: 'How it works', id: 'how-it-works' },
  { label: 'API', id: 'api' },
  { label: 'FAQ', id: 'faq' },
]

function navClass() {
  return 'focus-visible:ring-ring inline-flex shrink-0 items-center rounded-none px-1.5 py-1 text-xs text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 lg:px-2 lg:text-sm'
}

function scrollToId(id: string) {
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
</script>

<template>
  <header class="bg-background sticky top-0 z-40 border-b">
    <div class="flex h-12 min-w-0 items-center gap-1.5 px-3 sm:gap-2 sm:px-4 md:gap-3 md:px-6">
      <a href="#detect" class="flex shrink-0 items-center gap-2" aria-label="Genveil home" @click.prevent="scrollToId('detect')">
        <svg viewBox="0 0 32 32" class="text-primary size-6 shrink-0" aria-hidden="true">
          <rect x="1.5" y="1.5" width="29" height="29" fill="none" stroke="currentColor" stroke-width="2" />
          <rect x="5" y="5" width="5" height="5" fill="currentColor" />
          <rect x="22" y="5" width="5" height="5" fill="currentColor" />
          <rect x="5" y="22" width="5" height="5" fill="currentColor" />
          <rect x="22" y="22" width="5" height="5" fill="currentColor" />
        </svg>
        <span class="text-[15px] font-semibold tracking-tight">Genveil</span>
      </a>
      <nav class="flex min-w-0 flex-1 items-center gap-0.5 lg:gap-1" aria-label="Primary">
        <button
          v-for="link in links"
          :key="link.id"
          type="button"
          :class="navClass()"
          @click="scrollToId(link.id)"
        >
          {{ link.label }}
        </button>
      </nav>
      <a
        href="https://github.com/saihhold-zhao/genveil"
        class="text-muted-foreground hover:text-foreground hidden shrink-0 text-xs sm:inline lg:text-sm"
      >
        GitHub
      </a>
    </div>
  </header>
</template>
