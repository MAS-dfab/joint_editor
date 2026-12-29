<template>
  <BeamRow v-if="beams.length" label="to" :beams="beams" :model-value="now.to" :help="`The beam ${beam}'s sides are relative to: ref is towards it, opp is away from it`" @pick="emit('pick', sideKey(beam, now.side, $event))" @point="hover($event && `${beam}.${sideKey(beam, now.side, $event)}`)" />
  <div class="jd-picker-row">
  <div class="jd-segments jd-grow" role="radiogroup" @mouseleave="hover(null)">
    <button
      v-for="(label, key) in sides"
      :key="key"
      type="button"
      role="radio"
      :aria-checked="key === now.side"
      :class="{ 'jd-picked': key === now.side }"
      :title="`${label} of ${beam}${beams.length ? ` to ${now.to}` : ''}${beams.length && ['front', 'back'].includes(String(key)) ? SWAPS : ''}`"
      @mouseenter="hover(`${beam}.${sideKey(beam, String(key), now.to)}`)"
      @click="key !== now.side && emit('pick', sideKey(beam, String(key), now.to))"
    >
      {{ SHORT[key] ?? label }}
    </button>
  </div>
    <button
      v-if="stepId && field"
      type="button"
      class="jd-icon-button jd-pick-button"
      :class="{ 'jd-picked': picking }"
      :aria-pressed="picking"
      :title="picking ? 'Stop picking (Esc)' : `Pick a side of ${beam} in the view`"
      @click="picking ? stopPicking() : startPicking({ stepId: stepId!, field: field!, type: 'side', beam })"
    >
      <Crosshair class="size-4" />
    </button>
  </div>
  <small v-if="picking" class="jd-picking-hint">Click a side of {{ beam }} in the view{{ designer.picking?.label ? `: ${designer.picking.label}` : "" }} · Esc stops</small>
</template>

<script setup lang="ts">
/** Picks one of a beam's four long sides; pointing at one highlights it in the view. */
import { Crosshair } from "lucide-vue-next";
import { computed } from "vue";

import BeamRow from "./BeamRow.vue";
import { isPicking, startPicking, stopPicking } from "./picking";
import { designer, hover, others, sideAndBeam, sideKey, SWAPS } from "./state";

const SHORT: Record<string, string> = { ref: "Ref", front: "Front", opp: "Opp", back: "Back" };

const props = defineProps<{ modelValue: string; beam: string; stepId?: string; field?: string }>();
const picking = computed(() => Boolean(props.stepId && props.field && isPicking(props.stepId, props.field)));
const emit = defineEmits<{ pick: [value: string] }>();
const beams = computed(() => others(props.beam));
const now = computed(() => sideAndBeam(props.beam, props.modelValue));
const sides = computed(() => {
  const vocabulary = designer.state?.vocabulary;
  return vocabulary ? Object.fromEntries(vocabulary.order.sides.map((key) => [key, vocabulary.sides[key]])) : {};
});
</script>
