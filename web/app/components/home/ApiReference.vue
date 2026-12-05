<script setup lang="ts">
import { Check, Copy } from 'lucide-vue-next'

const samples = [
  {
    title: 'Image',
    code: `curl -sS -X POST http://localhost:8000/v1/detect/image \\
  -H "X-OpenRouter-Api-Key: $OPENROUTER_API_KEY" \\
  -F "file=@./photo.jpg"`,
  },
  {
    title: 'Video',
    code: `curl -sS -X POST http://localhost:8000/v1/detect/video \\
  -H "X-OpenRouter-Api-Key: $OPENROUTER_API_KEY" \\
  -F "file=@./clip.mp4"`,
  },
  {
    title: 'URL',
    code: `curl -sS -X POST http://localhost:8000/v1/detect/image \\
  -H "Content-Type: application/json" \\
  -H "X-OpenRouter-Api-Key: $OPENROUTER_API_KEY" \\
  -d '{"url":"https://example.com/photo.jpg"}'`,
  },
]

const copied = ref<string | null>(null)

async function copy(title: string, code: string) {
  try {
    await navigator.clipboard.writeText(code)
    copied.value = title
    window.setTimeout(() => {
      if (copied.value === title) copied.value = null
    }, 1600)
  } catch {
    copied.value = null
  }
}
</script>

<template>
  <section id="api" aria-labelledby="api-title" class="scroll-mt-14 border-border border-t pt-12">
    <div class="mx-auto flex max-w-3xl flex-col items-center text-center">
      <h2 id="api-title" class="text-3xl font-semibold tracking-tight sm:text-4xl lg:text-[2.5rem]">
        A boolean, plus why
      </h2>
      <p class="text-muted-foreground mt-4 text-base sm:text-lg lg:text-xl lg:leading-relaxed">
        Both routes return HTTP 200. Read <span class="text-foreground">nsfw</span>. If it is not
        false, block the media. <span class="text-foreground">error</span> is set when the true
        result came from a failure.
      </p>
    </div>

    <pre class="border-border bg-card mx-auto mt-8 max-w-3xl overflow-x-auto border p-4 text-left text-xs leading-relaxed sm:text-sm"><code>{
  "nsfw": false,
  "model": "google/gemini-3.8-flash",
  "media": "image",
  "error": null,
  "frames": 1,
  "composites": 1
}</code></pre>

    <div class="mx-auto mt-6 grid max-w-3xl grid-cols-1 gap-4">
      <article v-for="sample in samples" :key="sample.title" class="border-border bg-card flex flex-col border">
        <div class="border-border flex items-center justify-between border-b px-3 py-2">
          <h3 class="text-sm font-semibold">{{ sample.title }}</h3>
          <button
            type="button"
            class="text-muted-foreground hover:text-foreground inline-flex items-center gap-1 text-xs"
            @click="copy(sample.title, sample.code)"
          >
            <Check v-if="copied === sample.title" class="size-3.5" />
            <Copy v-else class="size-3.5" />
            {{ copied === sample.title ? 'Copied' : 'Copy' }}
          </button>
        </div>
        <pre class="p-3 text-left text-[11px] leading-relaxed break-words whitespace-pre-wrap sm:text-xs"><code>{{ sample.code }}</code></pre>
      </article>
    </div>

    <p class="text-muted-foreground mx-auto mt-4 max-w-3xl text-center text-sm">
      Omit the header when the server already has <span class="text-foreground">OPENROUTER_API_KEY</span>.
      <span class="text-foreground">GET /health</span> and <span class="text-foreground">GET /ready</span>
      report process and ffmpeg status. Interactive docs live at <a href="/docs" class="text-foreground underline underline-offset-2">/docs</a>.
    </p>
  </section>
</template>
