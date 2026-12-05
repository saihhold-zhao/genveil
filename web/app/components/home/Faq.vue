<script setup lang="ts">
const faqs = [
  {
    q: 'What does true mean?',
    a: 'The media is NSFW, or Genveil could not prove that it is safe. Block it either way.',
  },
  {
    q: 'Which model does this call?',
    a: 'Only google/gemini-3.8-flash on OpenRouter. That id is the official slug, and it is not a setting.',
  },
  {
    q: 'Where does my API key go?',
    a: 'Into the request header or the server environment. The browser can remember it for this tab only. It is not stored in the repo, the database, or the logs.',
  },
  {
    q: 'How is video checked?',
    a: 'ffmpeg pulls 2 frames per second. Those frames are stitched into grids of at most 16. Each grid is one image sent to the model. Any NSFW grid, or any error, returns true.',
  },
  {
    q: 'What if the video is long?',
    a: 'Clips over 120 seconds return true with error video_too_long. Genveil does not scan only the opening and call the rest safe.',
  },
  {
    q: 'Can other websites use my server key?',
    a: 'The API does not enable open CORS. Call it from your backend, or use the UI on the same origin. A per-request key overrides the server key for that call.',
  },
]
</script>

<template>
  <section id="faq" aria-labelledby="faq-title" class="scroll-mt-14 border-border border-t pt-12">
    <div class="mx-auto flex max-w-3xl flex-col items-center text-center">
      <h2 id="faq-title" class="text-3xl font-semibold tracking-tight sm:text-4xl lg:text-[2.5rem]">
        Frequently asked questions
      </h2>
    </div>
    <div class="mx-auto mt-10 grid max-w-3xl gap-4">
      <article v-for="item in faqs" :key="item.q" class="border-border bg-card border p-5 sm:p-6">
        <h3 class="text-lg font-semibold tracking-tight sm:text-xl">{{ item.q }}</h3>
        <p class="text-muted-foreground mt-2 text-sm leading-relaxed sm:text-base">{{ item.a }}</p>
      </article>
    </div>
  </section>
</template>
