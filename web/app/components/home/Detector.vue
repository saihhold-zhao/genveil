<script setup lang="ts">
import { Eye, EyeOff, Film, Image as ImageIcon } from 'lucide-vue-next'
import Button from '@/components/ui/button/Button.vue'

const STORAGE_KEY = 'genveil.openrouter_key'
const IMAGE_LIMIT = 20 * 1024 * 1024
const VIDEO_LIMIT = 100 * 1024 * 1024

type MediaMode = 'image' | 'video'

type DetectResult = {
  nsfw: boolean
  model: string
  media: string
  error: string | null
  frames: number
  composites: number
}

const mode = ref<MediaMode>('image')
const apiKey = ref('')
const remember = ref(true)
const showKey = ref(false)
const urlValue = ref('')
const file = ref<File | null>(null)
const previewUrl = ref('')
const dragOver = ref(false)
const loading = ref(false)
const result = ref<DetectResult | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)

const errorCopy: Record<string, string> = {
  missing_api_key: 'No OpenRouter key was provided. Add one here, or set it on the server.',
  llm_error: 'The model call failed. Genveil treated that as NSFW.',
  llm_timeout: 'The model call timed out. Genveil treated that as NSFW.',
  parse_error: 'The model reply was not a clear boolean. Genveil treated that as NSFW.',
  invalid_input: 'Genveil could not read that input. Treated as NSFW.',
  unsupported_type: 'That file does not match Image or Video. Treated as NSFW.',
  too_large: 'The file is over the size limit. Treated as NSFW.',
  video_too_long: 'Videos longer than 120 seconds are not partially scanned. Treated as NSFW.',
  ffmpeg_error: 'Frame extraction failed. Treated as NSFW.',
  fetch_error: 'The URL could not be fetched. Private addresses are blocked. Treated as NSFW.',
  network_error: 'The browser could not reach Genveil. Treated as NSFW.',
}

const accept = computed(() =>
  mode.value === 'image'
    ? 'image/jpeg,image/png,image/webp,image/gif'
    : 'video/mp4,video/webm,video/quicktime,.mkv,.mov',
)

const dropTitle = computed(() => (mode.value === 'image' ? 'an Image' : 'a Video'))

const hint = computed(() =>
  mode.value === 'image'
    ? 'PNG, JPG, WebP, GIF up to 20MB. Animated GIFs are sampled at 2 fps.'
    : 'MP4, WebM, MOV, MKV up to 100MB and 120 seconds. Sampled at 2 frames per second.',
)

onMounted(() => {
  apiKey.value = sessionStorage.getItem(STORAGE_KEY) ?? ''
})

watch([apiKey, remember], () => {
  if (!import.meta.client) return
  if (!remember.value || !apiKey.value) {
    sessionStorage.removeItem(STORAGE_KEY)
    return
  }
  sessionStorage.setItem(STORAGE_KEY, apiKey.value)
})

watch(mode, () => {
  clearFile()
  urlValue.value = ''
  result.value = null
})

onBeforeUnmount(() => {
  revokePreview()
})

function revokePreview() {
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  previewUrl.value = ''
}

function clearFile() {
  revokePreview()
  file.value = null
  if (fileInput.value) fileInput.value.value = ''
}

function setFile(next: File | null) {
  if (!next) return
  clearFile()
  file.value = next
  previewUrl.value = URL.createObjectURL(next)
  result.value = null
}

function onDrop(event: DragEvent) {
  dragOver.value = false
  const next = event.dataTransfer?.files?.[0]
  if (next) setFile(next)
}

function onPick(event: Event) {
  const input = event.target as HTMLInputElement
  setFile(input.files?.[0] ?? null)
}

function openPicker() {
  fileInput.value?.click()
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    openPicker()
  }
}

function localFailure(error: string, media: MediaMode): DetectResult {
  return {
    nsfw: true,
    model: 'google/gemini-3.8-flash',
    media,
    error,
    frames: 0,
    composites: 0,
  }
}

async function detect() {
  if (loading.value) return
  const media = mode.value
  const selected = file.value
  const remote = urlValue.value.trim()
  if (!selected && !remote) {
    result.value = localFailure('invalid_input', media)
    return
  }
  const limit = media === 'image' ? IMAGE_LIMIT : VIDEO_LIMIT
  if (selected && selected.size > limit) {
    result.value = localFailure('too_large', media)
    return
  }

  loading.value = true
  result.value = null
  const headers: Record<string, string> = {}
  const key = apiKey.value.trim()
  if (key) headers['X-OpenRouter-Api-Key'] = key

  try {
    let response: Response
    if (selected) {
      const body = new FormData()
      body.append('file', selected)
      response = await fetch(`/v1/detect/${media}`, { method: 'POST', headers, body })
    } else {
      headers['Content-Type'] = 'application/json'
      response = await fetch(`/v1/detect/${media}`, {
        method: 'POST',
        headers,
        body: JSON.stringify({ url: remote }),
      })
    }
    let payload: Partial<DetectResult> | null = null
    try {
      payload = (await response.json()) as Partial<DetectResult>
    } catch {
      payload = null
    }
    if (!payload || typeof payload.nsfw !== 'boolean') {
      result.value = localFailure('network_error', media)
      return
    }
    result.value = {
      nsfw: payload.nsfw !== false,
      model: payload.model || 'google/gemini-3.8-flash',
      media: payload.media || media,
      error: payload.error ?? null,
      frames: payload.frames ?? 0,
      composites: payload.composites ?? 0,
    }
  } catch {
    result.value = localFailure('network_error', media)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section id="detect" class="scroll-mt-14" aria-labelledby="detect-title">
    <h2 id="detect-title" class="sr-only">Try Genveil</h2>
    <form autocomplete="off" @submit.prevent="detect">

    <div class="border-border bg-card/40 border p-4 sm:p-5">
      <label class="text-foreground text-sm font-semibold" for="openrouter-key">
        OpenRouter API key
      </label>
      <p class="text-muted-foreground mt-1 max-w-3xl text-sm">
        Sent only as the <span class="text-foreground">X-OpenRouter-Api-Key</span> header to this
        Genveil server, which forwards it to OpenRouter. It is not written to logs or saved on the
        server. Leave this blank to use the server’s own key.
      </p>
      <div class="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center">
        <div class="relative min-w-0 flex-1">
          <input
            id="openrouter-key"
            v-model="apiKey"
            :type="showKey ? 'text' : 'password'"
            name="openrouter-key"
            autocomplete="off"
            autocapitalize="off"
            spellcheck="false"
            placeholder="Paste your OpenRouter key"
            class="border-input bg-background placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-ring/50 h-10 w-full min-w-0 rounded-none border px-3 pr-10 text-sm outline-none focus-visible:ring-[3px]"
          />
          <button
            type="button"
            class="text-muted-foreground hover:text-foreground absolute top-0 right-0 flex size-10 items-center justify-center"
            :aria-pressed="showKey"
            :aria-label="showKey ? 'Hide API key' : 'Show API key'"
            @click="showKey = !showKey"
          >
            <EyeOff v-if="showKey" class="size-4" />
            <Eye v-else class="size-4" />
          </button>
        </div>
        <label class="text-muted-foreground flex shrink-0 items-center gap-2 text-xs">
          <input v-model="remember" type="checkbox" class="accent-primary size-3.5" />
          Keep in this tab
        </label>
      </div>
    </div>

    <div class="mt-4 flex items-center gap-1" role="tablist" aria-label="Media type">
      <button
        type="button"
        role="tab"
        :aria-selected="mode === 'image'"
        class="inline-flex items-center gap-1.5 rounded-none border px-3 py-1.5 text-sm"
        :class="
          mode === 'image'
            ? 'border-primary bg-primary text-primary-foreground'
            : 'border-border text-muted-foreground hover:text-foreground'
        "
        @click="mode = 'image'"
      >
        <ImageIcon class="size-4" />
        Image
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="mode === 'video'"
        class="inline-flex items-center gap-1.5 rounded-none border px-3 py-1.5 text-sm"
        :class="
          mode === 'video'
            ? 'border-primary bg-primary text-primary-foreground'
            : 'border-border text-muted-foreground hover:text-foreground'
        "
        @click="mode = 'video'"
      >
        <Film class="size-4" />
        Video
      </button>
    </div>

    <div class="relative mt-4">
      <span class="upload-edge-light" aria-hidden="true">
        <span class="upload-edge-light-line" />
      </span>
      <div
        class="text-muted-foreground relative flex min-h-64 cursor-pointer items-center justify-center rounded-none border border-dashed text-sm transition-colors"
        :class="dragOver ? 'border-primary bg-primary/10' : 'border-border bg-background/50'"
        role="button"
        tabindex="0"
        data-upload-dropzone
        :aria-label="mode === 'image' ? 'Upload an image' : 'Upload a video'"
        @click="openPicker"
        @keydown="onKeydown"
        @dragover.prevent="dragOver = true"
        @dragleave.prevent="dragOver = false"
        @drop.prevent="onDrop"
      >
        <input
          ref="fileInput"
          class="sr-only"
          type="file"
          :accept="accept"
          @change="onPick"
        />
        <div v-if="!file" class="flex max-w-2xl flex-col items-center gap-4 px-6 py-12 text-center">
          <div
            class="border-primary/50 bg-primary/10 text-primary flex size-14 items-center justify-center border"
            aria-hidden="true"
          >
            <svg class="size-7" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" stroke-linejoin="miter">
              <g class="upload-arrow">
                <path d="M12 3v12" />
                <path d="M7 8l5-5 5 5" />
              </g>
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
            </svg>
          </div>
          <div class="text-foreground text-2xl font-semibold tracking-tight sm:text-4xl lg:text-[2.25rem] xl:text-[3rem]">
            <span class="block">
              <span class="drop-sway inline-block">Drop</span>
              or Upload
            </span>
            <span class="block">{{ dropTitle }}</span>
          </div>
          <p class="text-muted-foreground text-base">
            {{ mode === 'image' ? 'Genveil asks the locked model if it is NSFW.' : 'Frames are stitched into a grid, then checked.' }}
          </p>
          <p class="text-muted-foreground text-sm">{{ hint }}</p>
        </div>
        <div v-else class="relative flex w-full flex-col items-center gap-3 px-4 py-6">
          <div class="border-border relative inline-block max-h-80 overflow-hidden border bg-black/40">
            <img
              v-if="mode === 'image'"
              :src="previewUrl"
              alt="Selected image preview"
              class="mx-auto max-h-80 w-auto object-contain"
            />
            <video
              v-else
              :src="previewUrl"
              class="mx-auto max-h-80 w-auto"
              muted
              controls
              playsinline
              @click.stop
            />
            <div v-if="loading" class="scan-overlay pointer-events-none absolute inset-0 z-20 overflow-hidden" aria-hidden="true">
              <div class="scan-band" />
            </div>
          </div>
          <p class="text-foreground text-sm">{{ file.name }}</p>
          <button type="button" class="text-muted-foreground hover:text-foreground text-xs underline underline-offset-2" @click.stop="clearFile">
            Remove
          </button>
        </div>
      </div>
    </div>

    <div class="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center">
      <label class="sr-only" for="media-url">Media URL</label>
      <input
        id="media-url"
        v-model="urlValue"
        type="url"
        inputmode="url"
        autocomplete="off"
        spellcheck="false"
        :placeholder="mode === 'image' ? 'Or paste a public image URL' : 'Or paste a public video URL'"
        class="border-input bg-background placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-ring/50 h-10 min-w-0 flex-1 rounded-none border px-3 text-sm outline-none focus-visible:ring-[3px]"
      />
      <Button type="submit" size="lg" class="rounded-none px-6" :disabled="loading">
        {{ loading ? 'Detecting…' : 'Detect' }}
      </Button>
    </div>
    <p class="text-muted-foreground mt-2 text-xs">
      A file is used when one is selected. Otherwise Genveil fetches the URL. Detection can take a
      minute for video, because each stitched grid is its own model call.
    </p>

    <div
      v-if="result"
      class="mt-4 border p-5 sm:p-6"
      :class="result.nsfw ? 'border-destructive/70 bg-destructive/10' : 'border-green-600/70 bg-green-600/10'"
      role="status"
      aria-live="polite"
    >
      <p class="text-muted-foreground text-[11px] tracking-wide uppercase">nsfw</p>
      <p
        class="mt-1 text-5xl font-semibold tracking-tight sm:text-6xl lg:text-[4.5rem]"
        :class="result.nsfw ? 'text-destructive' : 'text-green-500'"
      >
        {{ result.nsfw ? 'true' : 'false' }}
      </p>
      <p v-if="result.error" class="text-warning mt-3 max-w-2xl text-sm">
        Fail closed. {{ errorCopy[result.error] || 'Something failed. Treated as NSFW.' }}
      </p>
      <p v-else class="text-muted-foreground mt-3 text-sm">
        {{ result.nsfw ? 'NSFW content detected.' : 'No NSFW content detected.' }}
      </p>
      <p class="text-muted-foreground mt-3 font-mono text-[11px]">
        {{ result.model }} · {{ result.media }} · {{ result.frames }} frames · {{ result.composites }} model calls
      </p>
    </div>
    </form>
  </section>
</template>

<style scoped>
.drop-sway {
  animation: drop-sway 1.8s ease-in-out infinite;
}
@keyframes drop-sway {
  0%,
  100% { transform: translateX(0); }
  25% { transform: translateX(-5px); }
  75% { transform: translateX(5px); }
}
.upload-arrow {
  transform-origin: 12px 9px;
  animation: upload-arrow-bounce 1.15s ease-in-out infinite;
}
@keyframes upload-arrow-bounce {
  0%,
  100% { transform: translateY(0); }
  40% { transform: translateY(-4px); }
  55% { transform: translateY(1px); }
  70% { transform: translateY(-2px); }
}
.upload-edge-light {
  pointer-events: none;
  position: absolute;
  inset: 0;
  z-index: 1;
  overflow: hidden;
}
.upload-edge-light-line {
  position: absolute;
  top: 0;
  left: 0;
  width: 6.5rem;
  height: 2px;
  background: linear-gradient(
    90deg,
    transparent,
    var(--color-blue-400) 46%,
    color-mix(in oklab, var(--color-blue-300) 70%, white)
  );
  offset-anchor: center;
  offset-path: inset(1px round 0);
  offset-rotate: auto;
  animation: upload-edge-light 2.6s linear infinite;
}
@keyframes upload-edge-light {
  to { offset-distance: 100%; }
}
.scan-overlay {
  background: color-mix(in oklab, var(--color-blue-500) 8%, transparent);
  box-shadow: inset 0 0 0 1px color-mix(in oklab, var(--color-blue-400) 45%, transparent);
}
.scan-band {
  position: absolute;
  left: 0;
  right: 0;
  top: 0;
  height: 18%;
  min-height: 24px;
  background: linear-gradient(to bottom, transparent, color-mix(in oklab, var(--color-blue-500) 30%, transparent));
  border-bottom: 2px solid var(--color-blue-300);
  box-shadow: 0 6px 18px 2px color-mix(in oklab, var(--color-blue-400) 60%, transparent);
  transform: translateY(-100%);
  animation: scan-sweep 2.4s linear infinite;
}
@keyframes scan-sweep {
  from { top: 0%; transform: translateY(-100%); }
  to { top: 100%; transform: translateY(-100%); }
}
@media (prefers-reduced-motion: reduce) {
  .drop-sway,
  .upload-arrow,
  .upload-edge-light-line,
  .scan-band {
    animation: none;
  }
  .upload-edge-light-line { display: none; }
}
</style>
