<template>
  <div v-if="base" class="jd-panel">
    <p v-if="base.error" class="jd-error" role="alert">{{ base.error }}</p>
    <p v-if="!settings.length" class="jd-hint">no parameters: everything follows from the beams.</p>
    <div v-for="one in settings" :key="one.name" class="jd-setting">
      <div class="jd-setting-what">
        <span :title="one.help">{{ one.name }}</span>
        <button v-if="one.given" class="jd-slash" title="Leave it to the joint again" @click="set(one, null)">reset</button>
      </div>
      <label v-if="one.kind === 'bool'" class="jd-check">
        <input type="checkbox" :checked="Boolean(one.value)" @change="set(one, ($event.target as HTMLInputElement).checked)" />
        {{ one.value ? "yes" : "no" }}
      </label>
      <select v-else-if="one.kind === 'choice'" :value="one.value ?? ''" @change="set(one, ($event.target as HTMLSelectElement).value)">
        <option v-for="option in one.options" :key="option" :value="option">{{ option }}</option>
      </select>
      <template v-else-if="one.kind === 'profile'">
        <div class="jd-row">
          <svg class="jd-profile" viewBox="-0.05 -0.05 1.1 1.1" role="img" aria-label="The profile"><polygon :points="drawn(one.value)" /></svg>
          <select v-if="profiles.length" class="jd-grow" aria-label="Profile" @change="take(one, ($event.target as HTMLSelectElement).selectedIndex - 1)">
            <option>choose one</option>
            <option v-for="profile in profiles" :key="profile.name">{{ profile.name }}</option>
          </select>
          <button v-else class="jd-slash" title="From a sections.json, as Rhino writes it. The points are copied into the joint." @click="load(one)">load profile</button>
        </div>
      </template>
      <div v-else class="jd-setting-number">
        <TextField class="jd-number" :model-value="number(dragged[one.name] ?? one.value)" @commit="set(one, $event)" />
        <span class="jd-unit">{{ { length: "mm", angle: "°" }[one.kind as string] ?? "" }}</span>
        <input type="range" :aria-label="one.name" :min="one.min ?? 0" :max="one.max ?? 100" :step="step(one)" :value="dragged[one.name] ?? Number(one.value ?? one.min ?? 0)" @input="slide(one, Number(($event.target as HTMLInputElement).value))" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
/** An existing joint's parameters, as compas_timber names them. What each does shows under the pointer. */
import { computed, reactive, shallowRef, watch } from "vue";

import { ask, designer, send, type Profile, type Setting } from "./state";
import TextField from "./TextField.vue";

const base = computed(() => designer.state?.base);
/** An existing joint is shown with the profile it comes with; one's own can have another. */
const settings = computed(() => base.value?.settings.filter((one) => one.kind !== "profile" || !designer.file.looking) ?? []);

/** What the sections.json that was opened has, until one is chosen. */
const profiles = shallowRef<Profile[]>([]);

async function load(one: Setting) {
  profiles.value = ((await ask("profiles")) as Profile[] | null) ?? [];
  if (profiles.value.length === 1) take(one, 0);
}

function take(one: Setting, index: number) {
  const profile = profiles.value[index];
  profiles.value = [];
  if (profile) set(one, profile.points);
}

/** The profile's outline in a square of 1 by 1, Y up as in Rhino. */
function drawn(value: Setting["value"]) {
  const points = Array.isArray(value) ? value : [];
  const xs = points.map(([x]) => x);
  const ys = points.map(([, y]) => y);
  const [left, low] = [Math.min(...xs), Math.min(...ys)];
  const size = Math.max(Math.max(...xs) - left, Math.max(...ys) - low) || 1;
  return points.map(([x, y]) => `${(x - left) / size},${1 - (y - low) / size}`).join(" ");
}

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
