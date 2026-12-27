<template>
  <div v-if="base" class="jd-panel">
    <p class="jd-hint">{{ base.help }}</p>
    <p v-if="base.error" class="jd-error" role="alert">{{ base.error }}</p>
    <p v-if="!base.settings.length" class="jd-hint">It has no numbers of its own: everything follows from the beams.</p>
    <div v-for="one in base.settings" :key="one.name" class="jd-setting">
      <div class="jd-setting-head">
        <strong>{{ one.label }}</strong>
        <button v-if="one.given" class="jd-link" title="Leave it to the joint again" @click="set(one, null)">reset</button>
        <span v-else-if="one.default === null" class="jd-auto" title="The joint works it out from the beams">auto</span>
      </div>
      <p>{{ one.help }}</p>
      <label v-if="one.kind === 'bool'" class="jd-check">
        <input type="checkbox" :checked="Boolean(one.value)" @change="set(one, ($event.target as HTMLInputElement).checked)" />
        {{ one.value ? "yes" : "no" }}
      </label>
      <select v-else-if="one.kind === 'choice'" :value="one.value ?? ''" @change="set(one, ($event.target as HTMLSelectElement).value)">
        <option v-for="option in one.options" :key="option" :value="option">{{ option }}</option>
      </select>
      <div v-else class="jd-row">
        <input type="range" class="jd-grow" :aria-label="one.label" :min="one.min ?? 0" :max="one.max ?? 100" :step="step(one)" :value="dragged[one.name] ?? one.value ?? one.min ?? 0" @input="slide(one, Number(($event.target as HTMLInputElement).value))" />
        <TextField class="jd-number" :model-value="number(dragged[one.name] ?? one.value)" @commit="set(one, $event)" />
        <span class="jd-unit">{{ { length: "mm", angle: "°" }[one.kind as string] ?? "" }}</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
/** An existing joint's numbers, each with what it does. */
import { computed, reactive, watch } from "vue";

import { designer, send, type Setting } from "./state";
import TextField from "./TextField.vue";

const base = computed(() => designer.state?.base);

const step = (one: Setting) => (one.kind === "number" ? 0.05 : one.kind === "angle" ? 1 : 0.5);
const number = (value: unknown) => (value === null || value === undefined ? "–" : String(value));

function set(one: Setting, value: unknown) {
  void send("set_base_value", { name: one.name, value });
}

/** Each value is a whole run of the joint: while dragging, the next is sent once the last is through. */
const dragged = reactive<Record<string, number>>({});
let waiting = false;
let latest: { one: Setting; value: number } | null = null;

function slide(one: Setting, value: number) {
  dragged[one.name] = value;
  latest = { one, value };
  if (!waiting) flush();
}

function flush() {
  if (!latest) return;
  const { one, value } = latest;
  latest = null;
  waiting = true;
  void send("set_base_value", { name: one.name, value, merge: `base:${one.name}` });
}

watch(
  () => designer.version,
  () => {
    waiting = false;
    if (latest) flush();
    else for (const name of Object.keys(dragged)) delete dragged[name];
  },
);
</script>
