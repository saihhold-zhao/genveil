<script setup lang="ts">
const steps = [
  {
    name: 'Send the media',
    text: 'POST an image or a video. Multipart upload, a public URL, or base64. Your OpenRouter key rides in a header, or in the server environment.',
  },
  {
    name: 'Sample and stitch',
    text: 'Images go straight to the model. Video is sampled at 2 frames per second and stitched into a grid of up to 16 frames. Longer clips make more grids.',
  },
  {
    name: 'Read true or false',
    text: 'The locked Gemini Flash model answers. NSFW is true. A clean frame is false. A timeout, a bad parse, or any other failure is also true.',
  },
]
</script>

<template>
  <section id="how-it-works" aria-labelledby="how-it-works-title" class="scroll-mt-14 border-border border-t pt-12">
    <div class="mx-auto flex max-w-3xl flex-col items-center text-center">
      <h2 id="how-it-works-title" class="text-3xl font-semibold tracking-tight sm:text-4xl lg:text-[2.5rem]">
        Detect NSFW in three steps
      </h2>
      <p class="text-muted-foreground mt-4 text-base sm:text-lg lg:text-xl lg:leading-relaxed">
        Built for AI website developers who need a boolean they can gate on, running on a server they control.
      </p>
    </div>

    <ol class="mt-8 grid grid-cols-1 gap-8 md:grid-cols-3 md:gap-6">
      <li v-for="(step, index) in steps" :key="step.name" class="flex h-full flex-col gap-4">
        <div class="border-border bg-muted/30 relative flex aspect-[4/3] w-full items-center justify-center overflow-hidden border">
          <div v-if="index === 0" class="border-border text-muted-foreground flex h-28 w-40 flex-col items-center justify-center border border-dashed text-xs">
            <span class="text-foreground text-sm font-semibold">Drop</span>
            image or video
          </div>
          <div v-else-if="index === 1" class="grid grid-cols-4 gap-1.5 p-4" aria-hidden="true">
            <span
              v-for="cell in 8"
              :key="cell"
              class="bg-primary/15 text-primary flex size-8 items-center justify-center border border-primary/40 text-[10px]"
            >
              {{ cell }}
            </span>
          </div>
          <div v-else class="flex items-center gap-3 font-mono text-2xl font-semibold">
            <span class="border border-green-600/70 px-3 py-2 text-green-500">false</span>
            <span class="text-muted-foreground text-sm">or</span>
            <span class="border-destructive/70 text-destructive border px-3 py-2">true</span>
          </div>
        </div>
        <div>
          <h3 class="flex items-baseline gap-2 text-lg font-semibold">
            <span class="text-primary">0{{ index + 1 }}</span>{{ step.name }}
          </h3>
          <p class="text-muted-foreground mt-2 text-sm">{{ step.text }}</p>
        </div>
      </li>
    </ol>
  </section>
</template>
