<template>
  <li
    ref="element"
    class="jd-marker"
    role="slider"
    tabindex="0"
    aria-label="How far the joint is shown"
    aria-valuemin="0"
    :aria-valuemax="last"
    :aria-valuenow="now"
    title="Drag it, or press ← →: shows the joint step by step"
    @pointerdown.prevent="emit('grab'), focus()"
    @keydown.left.prevent="emit('step', -1)"
    @keydown.right.prevent="emit('step', 1)"
  />
</template>

<script setup lang="ts">
/** The bar between the timeline's cards: the joint is shown as far as the cards before it make it. */
import { ref } from "vue";

defineProps<{ now: number; last: number }>();
const emit = defineEmits<{ grab: []; step: [by: number] }>();

const element = ref<HTMLElement | null>(null);
const focus = () => element.value?.focus();
defineExpose({ focus });
</script>
