<template>
  <div class="jd-actions jd-order">
    <button :title="step.suppressed ? 'Use it again' : 'Leave it out, without deleting it'" @click="emit('suppress')">
      <EyeOff v-if="!step.suppressed" class="size-4" />
      <Eye v-else class="size-4" />
      {{ step.suppressed ? "Unsuppress" : "Suppress" }}
    </button>
    <button :disabled="index === 0" title="Earlier in the timeline" @click="send('move_step', { id: step.id, to: index - 1 })">
      <ChevronLeft class="size-4" />
    </button>
    <button :disabled="index === last" title="Later in the timeline" @click="send('move_step', { id: step.id, to: index + 1 })">
      <ChevronRight class="size-4" />
    </button>
  </div>
</template>

<script setup lang="ts">
/** Leaves a step out, or moves it to before or after its neighbour. */
import { ChevronLeft, ChevronRight, Eye, EyeOff } from "lucide-vue-next";

import { send, type Step } from "./state";

defineProps<{ step: Step; index: number; last: number }>();
const emit = defineEmits<{ suppress: [] }>();
</script>
