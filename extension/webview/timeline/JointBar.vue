<template>
  <div class="jd-theme jd-bar">
    <div class="jd-topology" role="radiogroup" aria-label="How the beams meet">
      <button v-for="key in TOPOLOGIES" :key="key" type="button" role="radio" :aria-checked="key === topology" :title="state?.vocabulary.topologies[key]" @click="meet(key)">{{ key }}</button>
    </div>
    <select class="jd-bar-joint" :class="{ 'jd-as-written': !file.looking }" :value="value" aria-label="Joint" @change="pick(($event.target as HTMLSelectElement).value, $event.target as HTMLSelectElement)">
      <optgroup :label="`existing, ${topology}`">
        <option v-for="one in existing" :key="one.joint" :value="`look:${one.joint}`">{{ one.title }}</option>
      </optgroup>
      <optgroup v-if="mine.length" :label="`local/custom, ${topology}`">
        <option v-for="one in mine" :key="one.path" :value="`open:${one.path}`">{{ one.name }}</option>
      </optgroup>
      <optgroup label="new">
        <option :value="`scratch:${topology}`">from two beams</option>
      </optgroup>
    </select>
    <span v-if="busy" class="jd-hint">opening…</span>
  </div>
  <button v-if="file.looking" class="jd-theme jd-slash jd-start" title="Copies this joint, with its numbers as they are now, to a file of yours. There you can add to it." @click="ask('own')">start from this</button>
</template>

<script setup lang="ts">
/** How the beams meet, which joint is open, and the way to another: existing ones, one's own, or two beams. */
import { computed, ref } from "vue";

import { ask, designer, send } from "./state";

const TOPOLOGIES = ["T", "L", "X"];

const state = computed(() => designer.state);
const design = computed(() => state.value?.design);
const file = computed(() => designer.file);
const library = computed(() => designer.bridge?.library ?? []);
/** Two beams of one's own with nothing on them yet: how they meet is still open. */
const untouched = computed(() => Boolean(design.value) && !file.value.looking && !state.value?.base && design.value!.roles.length === 2 && !design.value!.steps.length);
const topology = computed(() => design.value?.topology ?? designer.bridge?.topology ?? "T");
const existing = computed(() => library.value.filter((one) => one.topology === topology.value));
const busy = ref(false);

/** One's own joints whose beams meet this way, and always the open one. */
const mine = computed(() => {
  const { path, mine: listed } = file.value;
  const alike = listed.filter((one) => one.path === path || one.topology === topology.value);
  if (!path || alike.some((one) => one.path === path)) return alike;
  return [...alike, { path, name: design.value?.name ?? designer.bridge?.module ?? path, topology: topology.value }];
});
const value = computed(() => (file.value.looking ? `look:${state.value?.base?.joint}` : `open:${file.value.path}`));

async function open(kind: "look" | "scratch" | "open", what: string) {
  busy.value = true;
  await ask(kind, what);
  busy.value = false;
}

/** To the existing joints whose beams meet so, the like of the open one first. One's own file stays as it is. */
function meet(key: string) {
  if (key === topology.value) return;
  if (untouched.value) {
    void send("set_design", { field: "topology", value: key });
    return;
  }
  const there = library.value.filter((one) => one.topology === key);
  const title = library.value.find((one) => one.joint === state.value?.base?.joint)?.title;
  const next = there.find((one) => one.title === title) ?? there[0];
  if (next) void open("look", next.joint);
}

function pick(chosen: string, select: HTMLSelectElement) {
  const at = chosen.indexOf(":");
  select.value = value.value; // until the other one is open
  void open(chosen.slice(0, at) as "look" | "scratch" | "open", chosen.slice(at + 1));
}
</script>
