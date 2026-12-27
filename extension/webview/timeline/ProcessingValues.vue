<template>
  <div v-for="(processing, number) in processings" :key="number" class="jd-machining">
    <span class="jd-machining-title">
      <span class="jd-swatch" :style="{ background: roleColor(processing.beam) }" />
      {{ processing.label }}, {{ plain(processing.beam) }}
    </span>
    <p v-if="!processing.cuts" class="jd-note">It takes no wood on these beams.</p>
    <div class="jd-btlx"><span>BTLx</span><span>{{ processing.kind }}</span></div>
    <details>
      <summary class="jd-slash">what the machine gets</summary>
    <dl>
      <template v-for="[name, value, help] in processing.values" :key="name">
        <dt>{{ name }}</dt>
        <dd>{{ value }}</dd>
        <dd class="jd-value-help">{{ help }}</dd>
      </template>
    </dl>
    </details>
  </div>
</template>

<script setup lang="ts">
/** What a machine gets for a processing: BTLx's values, each with what it says. */
import { plain, roleColor, type DesignerState } from "./state";

defineProps<{ processings: DesignerState["machining"] }>();
</script>
