<template>
  <div class="jd-beam-row">
    <span class="jd-field-label" :title="help">{{ label }}</span>
    <div class="jd-segments jd-grow" role="radiogroup" :aria-label="label" :title="help">
      <button
        v-for="role in beams"
        :key="role"
        type="button"
        role="radio"
        :aria-checked="role === modelValue"
        :class="{ 'jd-picked': role === modelValue }"
        @mouseenter="emit('point', role)"
        @mouseleave="emit('point', null)"
        @click="role !== modelValue && emit('pick', role)"
      >
        <span class="jd-swatch" :style="{ background: roleColor(role) }" />{{ role }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
/** The beam a side is relative to, where a joint has more than two. */
import { roleColor } from "./state";

defineProps<{ label: string; beams: string[]; modelValue: string; help?: string }>();
const emit = defineEmits<{ pick: [role: string]; point: [role: string | null] }>();
</script>
