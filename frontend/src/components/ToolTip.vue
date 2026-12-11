<script setup lang="ts">
defineProps<{ x: number; y: number; visible: boolean }>()
</script>

<template>
  <Teleport to="body">
    <div v-if="visible" class="tooltip" role="tooltip" :style="{ left: `${x}px`, top: `${y}px` }">
      <slot />
    </div>
  </Teleport>
</template>
