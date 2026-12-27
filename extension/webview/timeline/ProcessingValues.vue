<template>
  <div v-for="(processing, number) in processings" :key="number" class="jd-machining">
    <span class="jd-machining-title">
      <span class="jd-swatch" :style="{ background: roleColor(processing.beam) }" />
      {{ processing.label }}, {{ processing.beam }}
    </span>
    <p v-if="!processing.cuts" class="jd-note">It takes no wood on these beams.</p>
    <div class="jd-btlx"><span>BTLx</span><span>{{ processing.kind }}</span></div>
    <details :open="open">
      <summary class="jd-slash">BTLx parameters</summary>
    <dl>
      <template v-for="[name, value, help] in processing.values" :key="name">
        <dt :title="help">{{ name }}</dt>
        <dd>{{ value }}</dd>
      </template>
    </dl>
    </details>
  </div>
</template>

<script setup lang="ts">
/** A processing as BTLx has it: its parameters, under their own names. What each says shows under the pointer. */
import { roleColor, type DesignerState } from "./state";

defineProps<{ processings: DesignerState["machining"]; open?: boolean }>();
</script>
