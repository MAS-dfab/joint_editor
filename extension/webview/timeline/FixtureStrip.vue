<template>
  <div class="jd-fixtures" aria-label="Fixtures">
    <span class="jd-fixtures-title" :title="SUMMARY_HELP">Beams</span>
    <div class="jd-fixture-list" role="radiogroup" aria-label="The Fixture the joint is drawn on">
      <button
        v-for="row in fixtures.list"
        :key="row.id"
        type="button"
        role="radio"
        class="jd-fixture"
        :aria-checked="row.id === fixtures.chosen"
        :aria-disabled="impossible(row)"
        :title="tooltip(row)"
        @click="choose(row)"
      >
        <span v-if="row.status === 'error' && !impossible(row)" class="jd-dot jd-dot-error" />
        {{ row.name }}
      </button>
    </div>
    <button class="jd-slash" title="A copy of these beams, to change" :disabled="!form" @click="duplicate">copy</button>
    <button class="jd-slash" :aria-expanded="open" title="How wide and high these beams are" :disabled="!form" @click="open = !open">beam sizes</button>
  </div>

  <div v-if="open && form" class="jd-theme jd-fixture-form" role="dialog" aria-label="Fixture">
    <div v-if="form.own" class="jd-row">
      <TextField class="jd-grow" :model-value="form.name" title="The Fixture's name" @commit="send('fixture_rename', { name: $event })" />
      <button class="jd-tool jd-danger" title="Delete this Fixture" @click="send('fixture_remove')"><Trash2 class="size-4" /></button>
      <button class="jd-tool" title="Close (Esc)" @click="open = false"><X class="size-4" /></button>
    </div>
    <div v-else class="jd-row">
      <strong class="jd-grow">{{ form.name }}</strong>
      <button class="jd-button jd-primary" @click="duplicate">Duplicate to change</button>
      <button class="jd-tool" title="Close (Esc)" @click="open = false"><X class="size-4" /></button>
    </div>
    <template v-if="form.angle !== null">
      <label class="jd-fixture-row">
        <span>Angle °</span>
        <TextField class="jd-wide" :disabled="!form.own" :model-value="form.angle" title="Between the two beams" @commit="set('angle', $event)" />
      </label>
      <label class="jd-fixture-row">
        <span>Slope °</span>
        <TextField class="jd-wide" :disabled="!form.own" :model-value="form.slope ?? 0" title="How steeply the first beam leans" @commit="set('slope', $event)" />
      </label>
    </template>
    <div v-for="(beam, index) in form.beams" :key="index" class="jd-fixture-row">
      <span class="jd-step-label" :title="`${beam.role}: width × height, mm`">{{ beam.role }}</span>
      <TextField :disabled="!form.own" :model-value="beam.width" title="Width, mm" @commit="set('width', $event, index)" />
      <span>×</span>
      <TextField :disabled="!form.own" :model-value="beam.height" title="Height, mm" @commit="set('height', $event, index)" />
    </div>
    <p v-if="chosen?.message" class="jd-error">{{ chosen.message }}</p>
    <p v-if="form.own" class="jd-hint">Saved in the module's .fixture.json, where its axes can be edited too.</p>
  </div>
</template>

<script setup lang="ts">
/** The Fixtures the joint is tried against (ADR-0019): how it came out on each, the one it is
 * drawn on, and the beams of that one. They are there for hand-written joints too. */
import { Trash2, X } from "lucide-vue-next";
import { computed, onBeforeUnmount, onMounted, ref } from "vue";

import { designer, send, type BridgeState, type FixtureRow } from "./state";
import TextField from "./TextField.vue";

const props = defineProps<{ fixtures: BridgeState["fixtures"] }>();
const open = ref(false);

const form = computed(() => props.fixtures.form);
const chosen = computed(() => props.fixtures.list.find((row) => row.id === props.fixtures.chosen));

const SUMMARY_HELP = "The joint is run on each of them. A green one ran without an error; whether it is a good joint there is for you to see.";
/** Whether an existing joint can't be made on these beams: nothing to try there. One's own may still get to work on them. */
function impossible(row: FixtureRow) {
  return designer.file.looking && row.status === "error" && row.id !== props.fixtures.chosen;
}
function choose(row: FixtureRow) {
  if (impossible(row)) designer.notice = designer.state?.base?.needs || row.message;
  else void send("fixture", { id: row.id });
}
function tooltip(row: FixtureRow) {
  if (impossible(row)) return designer.state?.base?.needs || row.message || "";
  const outcome = { ok: "The joint runs on it", error: row.message ?? "The joint fails on it", pending: "Being tried" }[row.status];
  return `${outcome}${row.own ? "" : "\nShips with Joint Editor"}`;
}

const escaped = (event: KeyboardEvent) => {
  if (event.key === "Escape") open.value = false;
};
onMounted(() => window.addEventListener("keydown", escaped));
onBeforeUnmount(() => window.removeEventListener("keydown", escaped));

async function duplicate() {
  await send("fixture_copy");
  open.value = true;
}

function set(field: string, text: string, index?: number) {
  const value = Number(text.trim().replace(",", "."));
  if (text.trim() && Number.isFinite(value)) {
    void send("fixture_set", { field, value, index });
    return;
  }
  designer.notice = `${text || "nothing"} is not a number`;
  designer.version += 1; // puts the field back
}
</script>
