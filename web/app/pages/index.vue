<script setup lang="ts">
import Button from '@/components/ui/button/Button.vue'

function scrollToApi() {
  document.getElementById('api')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
</script>

<template>
  <main class="bg-background text-foreground px-3 py-6 sm:px-4 sm:py-8 lg:px-6">
    <header class="mx-auto flex w-full min-w-0 max-w-5xl flex-col items-center gap-3 text-center">
      <h1 class="max-w-full min-w-0 text-4xl font-semibold tracking-tight sm:text-5xl lg:text-[3.75rem] xl:text-[4.5rem]">
        <span class="block">
          Block
          <span class="h1-textbox">
            <span aria-hidden="true" class="h1-handle tl" />
            <span aria-hidden="true" class="h1-handle tr" />
            <span aria-hidden="true" class="h1-handle bl" />
            <span aria-hidden="true" class="h1-handle br" />
            NSFW<span aria-hidden="true" class="h1-caret" />
          </span>
        </span>
        <span class="block">before it ships</span>
      </h1>
      <p class="text-primary font-mono text-xs tracking-wide sm:text-sm">
        google/gemini-3.8-flash · 2 frames / second · fail closed
      </p>
      <p class="text-muted-foreground max-w-md text-base md:max-w-2xl md:text-lg lg:text-[1.25rem] lg:leading-relaxed">
        Self-hosted detection for images and video. Paste your OpenRouter key, try a file, then call the same API from your product.
      </p>
      <Button size="lg" class="mt-2 rounded-none px-6" @click="scrollToApi">
        Read the API
      </Button>
    </header>

    <div class="mx-auto mt-8 w-full max-w-5xl">
      <HomeDetector />
      <HomeHowItWorks class="mt-4" />
      <HomeFeatures class="mt-4" />
      <HomeApiReference class="mt-4" />
      <HomeFaq class="mt-4" />

      <section id="deploy" class="scroll-mt-14 border-border mt-4 border-t pt-12 pb-4">
        <div class="mx-auto flex max-w-3xl flex-col items-center text-center">
          <h2 class="text-3xl font-semibold tracking-tight sm:text-4xl lg:text-[2.5rem]">
            Run it on your server
          </h2>
          <p class="text-muted-foreground mt-4 text-base sm:text-lg lg:text-xl">
            Docker ships the API, the UI, and ffmpeg. Put your key in the environment. Nothing else is required.
          </p>
          <pre class="border-border bg-card mt-6 w-full overflow-x-auto border p-4 text-left text-xs sm:text-sm"><code>docker compose up --build</code></pre>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.h1-textbox {
  position: relative;
  display: inline-block;
  padding: 0 0.15em;
  margin: 0.22em 0.16em;
  border: 1.5px solid var(--color-blue-500);
  border-radius: 0;
  background: color-mix(in oklab, var(--background) 88%, var(--color-blue-950));
  color: var(--foreground);
  font-family: var(--font-mono);
}
.h1-handle {
  position: absolute;
  --h: clamp(6px, 0.11em, 10px);
  width: var(--h);
  height: var(--h);
  background: var(--background);
  border: 1.5px solid var(--color-blue-500);
  border-radius: 0;
  pointer-events: none;
}
.h1-handle.tl { top: calc(-0.06em - var(--h) / 2); left: calc(-0.06em - var(--h) / 2); }
.h1-handle.tr { top: calc(-0.06em - var(--h) / 2); right: calc(-0.06em - var(--h) / 2); }
.h1-handle.bl { bottom: calc(-0.06em - var(--h) / 2); left: calc(-0.06em - var(--h) / 2); }
.h1-handle.br { bottom: calc(-0.06em - var(--h) / 2); right: calc(-0.06em - var(--h) / 2); }
.h1-caret {
  display: inline-block;
  width: max(2px, 0.04em);
  height: 0.9em;
  margin-left: 0.08em;
  vertical-align: -0.08em;
  background: var(--color-blue-400);
  animation: h1-blink 1s steps(1, end) infinite;
}
@keyframes h1-blink {
  50% { opacity: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .h1-caret { animation: none; }
}
</style>
