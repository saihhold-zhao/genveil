<script setup lang="ts">
import { buttonVariants, type ButtonVariants } from '@/lib/button-variants'
import { cn } from '@/lib/utils'

const props = withDefaults(
  defineProps<{
    variant?: ButtonVariants['variant']
    size?: ButtonVariants['size']
    class?: string
    type?: 'button' | 'submit' | 'reset'
  }>(),
  { type: 'button' },
)
</script>

<template>
  <button
    data-slot="button"
    :type="type"
    :class="cn(buttonVariants({ variant, size }), props.class)"
  >
    <slot />
  </button>
</template>
