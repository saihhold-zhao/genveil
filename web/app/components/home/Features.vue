<script setup lang="ts">
const features = [
  {
    title: 'Unknown means NSFW',
    text: 'Timeouts, parse failures, bad files, and model errors all return true. A client that only reads the boolean still fails closed.',
    mark: 'true',
  },
  {
    title: 'Video becomes one image',
    text: 'Two frames every second, letterboxed into a grid the vision model can actually see. If any grid is NSFW, the video is NSFW.',
    mark: '2 fps',
  },
  {
    title: 'Your key, not ours',
    text: 'Set OPENROUTER_API_KEY on the server, or pass X-OpenRouter-Api-Key per request. The web UI can keep the key in this tab. It is never logged.',
    mark: 'header',
  },
  {
    title: 'One model, on purpose',
    text: 'Detection is locked to google/gemini-3.8-flash. A request cannot swap in a different model.',
    mark: 'locked',
  },
]
</script>

<template>
  <section id="features" aria-labelledby="features-title" class="scroll-mt-14 border-border border-t pt-12">
    <div class="mx-auto flex w-full min-w-0 max-w-3xl flex-col items-center text-center">
      <h2 id="features-title" class="max-w-full min-w-0 text-balance text-3xl font-semibold tracking-tight sm:text-4xl lg:text-[2.5rem]">
        A filter that refuses to guess safe
      </h2>
      <p class="text-muted-foreground mt-4 text-lg sm:text-xl lg:text-[1.35rem] lg:leading-relaxed">
        Genveil is the check you run before an upload or a generation goes live.
      </p>
    </div>

    <ul class="mt-10 grid grid-cols-1 gap-4 md:grid-cols-2">
      <li v-for="feature in features" :key="feature.title" class="border-border bg-card border p-5 sm:p-6">
        <p class="text-primary font-mono text-[11px] tracking-wide uppercase">{{ feature.mark }}</p>
        <h3 class="mt-2 text-2xl font-semibold tracking-tight sm:text-[1.7rem]">{{ feature.title }}</h3>
        <p class="text-muted-foreground mt-2 text-sm leading-relaxed sm:text-base">{{ feature.text }}</p>
      </li>
    </ul>
  </section>
</template>
