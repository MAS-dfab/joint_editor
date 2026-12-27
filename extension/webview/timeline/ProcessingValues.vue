<template>
  <div v-for="(processing, number) in processings" :key="number" class="jd-machining">
    <span class="jd-machining-title">
      <span class="jd-swatch" :style="{ background: roleColor(processing.beam) }" />
      {{ processing.label }} on {{ processing.beam }}
    </span>
    <p v-if="!processing.cuts" class="jd-note">It takes no wood here: the beam ends there already.</p>
    <dl>
      <template v-for="[name, value, help] in processing.values" :key="name">
        <dt>{{ name }}</dt>
        <dd>{{ value }}</dd>
        <dd class="jd-value-help">{{ help }}</dd>
      </template>
    </dl>
    <small class="jd-hint">{{ processing.kind }} in BTLx. The pink wood is what it takes away.</small>
  </div>
</template>

<script setup lang="ts">
/** What a machine gets for a processing: BTLx's values, each with what it says. */
import { roleColor, type DesignerState } from "./state";

defineProps<{ processings: DesignerState["machining"] }>();
</script>
