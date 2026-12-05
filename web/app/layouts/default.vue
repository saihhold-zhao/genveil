<template>
  <div class="bg-background flex min-h-svh flex-col">
    <LayoutAppHeader />
    <div class="flex min-w-0 flex-1 flex-col">
      <slot />
    </div>
    <LayoutAppFooter />
  </div>
</template>
