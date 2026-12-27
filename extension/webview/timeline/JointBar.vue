<template>
  <div class="jd-theme jd-bar">
    <select class="jd-bar-joint" :value="value" aria-label="Joint" @change="pick(($event.target as HTMLSelectElement).value, $event.target as HTMLSelectElement)">
      <optgroup label="New">
        <option value="scratch:T">from two beams</option>
      </optgroup>
      <optgroup v-if="mine.length" label="Mine">
        <option v-for="one in mine" :key="one.path" :value="`open:${one.path}`">{{ one.name }}</option>
      </optgroup>
      <optgroup v-for="topology in ['L', 'T', 'X']" :key="topology" :label="`Existing, ${topology}`">
        <option v-for="one in library.filter((o) => o.topology === topology)" :key="one.joint" :value="`look:${one.joint}`">{{ one.title }} ({{ topology }})</option>
      </optgroup>
    </select>
    <div v-if="scratch" class="jd-segments jd-bar-topology" role="radiogroup" aria-label="How the beams meet">
      <button v-for="key in ['L', 'T', 'X']" :key="key" type="button" role="radio" :aria-checked="key === design?.topology" :class="{ 'jd-picked': key === design?.topology }" :title="state?.vocabulary.topologies[key]" @click="send('set_design', { field: 'topology', value: key })">{{ key }}</button>
    </div>
    <button v-if="file.looking" class="jd-button jd-primary" title="Copies this joint, with its numbers as they are now, to a file of yours. There you can add to it." @click="ask('own')">Start my own from this</button>
  </div>
</template>

<script setup lang="ts">
/** Which joint is open, and the way to another: existing ones, one's own, or two beams. */
import { computed } from "vue";

import { ask, designer, send } from "./state";

const state = computed(() => designer.state);
const design = computed(() => state.value?.design);
const file = computed(() => designer.file);
const library = computed(() => designer.bridge?.library ?? []);
const scratch = computed(() => Boolean(design.value) && !state.value?.base && design.value!.roles.length === 2);

/** One's own joints, the open one included when it is not in the open folder. */
const mine = computed(() => {
  const { path, mine: listed } = file.value;
  if (!path || listed.some((one) => one.path === path)) return listed;
  return [...listed, { path, name: design.value?.name ?? designer.bridge?.module ?? path }];
});
const value = computed(() => (file.value.looking ? `look:${state.value?.base?.joint}` : `open:${file.value.path}`));

async function pick(chosen: string, select: HTMLSelectElement) {
  const at = chosen.indexOf(":");
  const [kind, what] = [chosen.slice(0, at), chosen.slice(at + 1)];
  select.value = value.value; // until the other one is open
  await ask(kind as "look" | "scratch" | "open", what);
}
</script>
