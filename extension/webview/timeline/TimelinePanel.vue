<template>
  <section v-if="state" class="jd-timeline" aria-label="Timeline">
    <div class="jd-timeline-tools">
      <button class="jd-tool" title="Undo (Ctrl+Z)" :disabled="!state.canUndo" @click="send('undo')"><Undo2 class="size-4" /></button>
      <button class="jd-tool" title="Redo (Ctrl+Y)" :disabled="!state.canRedo" @click="send('redo')"><Redo2 class="size-4" /></button>
    </div>
    <div v-if="!designer.file.looking" class="jd-timeline-add">
      <button ref="addButton" class="jd-add-button" :aria-expanded="adding" :title="state.beam ? `Add a step to ${state.beam}` : 'Add a step'" @click="toggleMenu">add</button>
      <button v-if="state.beam" class="jd-tool jd-for-beam" :title="`New steps go on ${state.beam}. Click to let go of it.`" @click="send('beam')">
        <span class="jd-swatch" :style="{ background: roleColor(state.beam) }" />{{ state.beam }}<X class="size-3.5" />
      </button>
      <Teleport to="body">
      <div v-if="adding" class="jd-catalogue-backdrop" @click="adding = false" />
      <div v-if="adding" class="jd-theme jd-add-menu jd-catalogue" role="menu" :style="{ ...menuStyle, width: shown.length > 2 ? menuStyle.width : '460px' }" @keydown.escape="adding = false">
        <label class="jd-catalogue-search">
          <Search class="size-4" />
          <input ref="search" v-model="query" placeholder="Find: cut, lap, hole…" aria-label="Find a processing" @keydown.enter="addFirst" />
          <button type="button" class="jd-tool" title="Close (Esc)" @click="adding = false"><X class="size-4" /></button>
        </label>
        <div class="jd-segments jd-beams jd-catalogue-beams" role="radiogroup" aria-label="Which beam">
          <button
            v-for="role in state.design.roles"
            :key="role"
            type="button"
            role="radio"
            :aria-checked="role === on"
            :class="{ 'jd-picked': role === on }"
            :style="role === on ? { borderColor: roleColor(role) } : {}"
            @click="look(role)"
          >
            <span class="jd-swatch" :style="{ background: roleColor(role) }" />{{ role }}
          </button>
        </div>
        <div class="jd-catalogue-columns" :style="{ gridTemplateColumns: `repeat(${shown.length}, minmax(0, 1fr))` }">
          <section v-for="category in shown" :key="category.key" :style="{ '--jd-category': CATEGORY_COLORS[category.key] }">
            <h5 :title="category.help">{{ category.label }}</h5>
            <button
              v-for="kind in category.kinds"
              :key="kind.key"
              role="menuitem"
              :aria-disabled="Boolean(offers[kind.key])"
              :title="offers[kind.key] || kind.help"
              @mouseenter="pointed = kind.key"
              @focus="pointed = kind.key"
              @click="add(kind.key)"
            >
              <component :is="STEP_ICONS[kind.key]" class="size-4" />
              {{ kind.label }}
            </button>
            <p v-if="!category.kinds.length" class="jd-catalogue-none">None found</p>
          </section>
        </div>
        <footer>
          <!-- All in one place, one seen: the menu grows upwards, so a longer text would move the buttons under the pointer. -->
          <div class="jd-catalogue-help">
            <p v-for="kind in shown.flatMap((category) => category.kinds)" :key="kind.key" :class="{ 'jd-seen': kind.key === pointed }">
              <strong>{{ kind.label }}</strong>: <span v-if="offers[kind.key]" class="jd-why">{{ offers[kind.key] }}.</span> {{ kind.help }}
              <em v-if="kind.makes"> Later steps use what it makes by name.</em>
            </p>
            <p :class="{ 'jd-seen': !pointedKind }">Added to {{ on }}, after the selected step. Point at a step to read what it does.</p>
          </div>
          <button v-if="shown.length < catalogue.length" class="jd-tool" @click="everything = true">Measurements and anchors…</button>
        </footer>
      </div>
      </Teleport>
    </div>

    <ol
      ref="list"
      class="jd-steps"
      @dragover.prevent="dragOver($event, steps.length)"
      @drop.prevent="drop"
      @click.self="send('select', null)"
    >
      <template v-for="(card, place) in cards" :key="card.key">
        <TimelineBar v-if="bar === place" ref="handle" :now="place" :last="cards.length" @grab="grab" @step="slideBy" />
        <li v-if="card.first && gap === card.index && dragging" class="jd-gap" aria-hidden="true" />
        <li
          v-if="!card.step"
          class="jd-step jd-base-step"
          :class="{ 'jd-selected': card.key === state.selected, 'jd-rolled-back': place >= bar }"
          :title="card.planes ? card.planes.about || 'What the next processing is made from. Click to see it.' : 'Comes with the joint. Click to see the wood it takes.'"
          data-card
          @click="send('select', { id: card.key === state.selected ? null : card.key })"
        >
          <div class="jd-card-head">
            <span class="jd-step-number">{{ place + 1 }}</span>
            <component :is="STEP_ICONS[card.planes.kind]" v-if="card.planes" class="size-3.5 jd-card-muted" />
            <span class="jd-step-label">{{ card.name }}</span>
          </div>
          <div class="jd-card-body">
            <span v-if="card.beam" class="jd-card-beam"><span class="jd-swatch" :style="{ background: roleColor(card.beam) }" />{{ card.beam }}</span>
            <span v-if="card.planes?.label" class="jd-card-beam jd-as-written">{{ card.planes.label }}</span>
          </div>
          <div v-if="card.uses.length" class="jd-card-uses" :title="`Made from ${card.uses.join(', ')}`">
            <span>uses</span>
            <code v-for="name in card.uses" :key="name">{{ name }}</code>
          </div>
        </li>
        <li
          v-else
          class="jd-step"
          :class="[
            `jd-${status(card.step)}`,
            { 'jd-pair': card.part.linked, 'jd-pair-second': card.part.at === 1, 'jd-with-selected': card.part.linked && card.step.id === state.selected && card.part.at !== state.part },
            { 'jd-selected': isOpen(card.step, card.part), 'jd-rolled-back': place >= bar },
          ]"
          :style="{ '--jd-category': categoryColor(card.step) }"
          draggable="true"
          :title="tooltip(card.step, place)"
          data-card
          @click="send('select', { id: isOpen(card.step, card.part) ? null : card.step.id, part: card.part.at })"
          @dragstart="dragStart($event, card.step.id)"
          @dragend="dragEnd"
          @dragover.prevent.stop="dragOverStep($event, card.index)"
          @drop.prevent.stop="drop"
        >
          <div class="jd-card-head">
            <span class="jd-step-number">{{ place + 1 }}</span>
            <span class="jd-step-label">{{ card.name }}</span>
            <TriangleAlert v-if="status(card.step) === 'error'" class="size-3.5 jd-step-alert" />
            <EyeOff v-else-if="card.step.suppressed" class="size-3.5 jd-card-muted" />
          </div>
          <div class="jd-card-body">
            <code v-if="output(card.step)" class="jd-card-output" :title="`What it makes public: self.${output(card.step)!.name}`">
              {{ output(card.step)!.name }}<span v-if="output(card.step)!.value" class="jd-card-value"> = {{ output(card.step)!.value }}</span>
            </code>
            <span v-for="role in card.part.beams" :key="role" class="jd-card-beam" :title="`Works on ${role}`">
              <span class="jd-swatch" :style="{ background: roleColor(role) }" />{{ role }}
            </span>
          </div>
          <div v-if="card.uses.length" class="jd-card-uses" :title="`Uses ${card.uses.join(', ')}`">
            <span>uses</span>
            <code v-for="name in card.uses" :key="name">{{ name }}</code>
          </div>
        </li>
      </template>
      <TimelineBar v-if="cards.length && bar === cards.length" ref="handle" :now="bar" :last="cards.length" @grab="grab" @step="slideBy" />
      <li v-if="gap === steps.length && dragging" class="jd-gap" aria-hidden="true" />
      <li v-if="!steps.length" class="jd-empty">
        <template v-if="designer.file.looking">click a card to see its plane or the wood it takes; slide the bar to go step by step.</template>
        <template v-else>click a beam, then add a processing to it:</template>
      </li>
    </ol>
  </section>
</template>

<script setup lang="ts">
import { EyeOff, Redo2, Search, TriangleAlert, Undo2, X } from "lucide-vue-next";
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";

import { CATEGORY_COLORS, STEP_ICONS } from "./icons";
import { designer, roleColor, send, type PlanesCard, type Step } from "./state";
import TimelineBar from "./TimelineBar.vue";

const state = computed(() => designer.state);
const steps = computed(() => state.value?.design.steps ?? []);

const adding = ref(false);
const addButton = ref<HTMLElement | null>(null);
const menuStyle = ref<Record<string, string>>({});

const query = ref("");
const pointed = ref<string | null>(null);
const search = ref<HTMLInputElement | null>(null);

/** The beam a new step goes on. */
const on = ref("");
/** Every kind, and why it can't start on that beam as the beams are now, or "": Python tries them (offers.py). */
const offers = ref<Record<string, string>>({});

/** The same list on every beam and however they meet; what finds no place on this one is grey and says why. */
async function look(role: string) {
  on.value = role;
  const answer = await send("offers", { beam: role });
  if (on.value === role) offers.value = answer?.offers ?? {};
}

/** The kinds of step by category, as found by the search. */
const catalogue = computed(() => {
  const vocabulary = state.value?.vocabulary;
  if (!vocabulary) return [];
  const words = query.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return vocabulary.order.categories.map((key) => {
    const category = vocabulary.categories[key];
    return {
      key,
      label: category.label,
      help: category.help,
      kinds: vocabulary.order.stepKinds
        .map((kindKey) => ({ key: kindKey, ...vocabulary.stepKinds[kindKey] }))
        .filter((kind) => kind.category === key)
        .filter((kind) => words.every((word) => `${kind.label} ${kind.help} ${category.label}`.toLowerCase().includes(word))),
    };
  });
});

/** Planes, and what can be done to a beam with them; measurements and anchors are a click or a search away. */
const everything = ref(false);
const shown = computed(() => {
  if (everything.value || query.value.trim()) return catalogue.value;
  return catalogue.value.filter((category) => ["geometry", "beams", "processing"].includes(category.key));
});

const pointedKind = computed(() => (pointed.value ? state.value?.vocabulary.stepKinds[pointed.value] : null));

/** The menu opens above the + button; it lives outside the panel, which would clip it. */
function toggleMenu() {
  const box = addButton.value?.getBoundingClientRect();
  const width = Math.min(820, window.innerWidth - 24);
  if (box) menuStyle.value = { left: `${Math.max(12, Math.min(box.left, window.innerWidth - width - 12))}px`, bottom: `${window.innerHeight - box.top + 6}px`, width: `${width}px` };
  adding.value = !adding.value;
  query.value = "";
  everything.value = false;
  pointed.value = null;
  if (!adding.value) return;
  offers.value = {};
  void look(state.value?.beam ?? state.value?.design.roles[0] ?? "");
  nextTick(() => search.value?.focus());
}

/** Enter adds the best match: one whose name has the words, before one whose help has them. */
function addFirst() {
  const found = shown.value.flatMap((category) => category.kinds);
  const words = query.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const byName = found.find((kind) => words.every((word) => kind.label.toLowerCase().includes(word)));
  const first = byName ?? found[0];
  if (first) add(first.key);
}
const dragging = ref<string | null>(null); // a step id
const gap = ref<number | null>(null); // where it would go: before steps[gap]

function add(kind: string) {
  if (offers.value[kind]) {
    pointed.value = kind; // the text below says why not
    return;
  }
  adding.value = false;
  send("add_step", { kind, beam: on.value });
}

function kindOf(step: Step) {
  return state.value?.vocabulary.stepKinds[step.kind];
}

function categoryColor(step: Step) {
  return CATEGORY_COLORS[kindOf(step)?.category ?? ""] ?? "#888";
}

/** What the step makes public (a property of the joint), and its value if it is a number. */
function output(step: Step) {
  const kind = kindOf(step);
  if (!kind?.makes || !step.fields.name) return null;
  const result = state.value?.results[step.id];
  const unit = step.kind === "angle" ? "°" : " mm";
  return { name: String(step.fields.name), value: result === undefined ? "" : `${result}${unit}` };
}

/** The beams it cuts; not the one a pocket only makes room for. */
function beamsOf(step: Step) {
  const fields = kindOf(step)?.fields ?? [];
  return fields.filter((field) => field.type === "role" && field.key !== "other").map((field) => String(step.fields[field.key])).filter(Boolean);
}

/** Its nodes: one, or two where it is a processing in each beam. */
function partsOf(step: Step) {
  const names = kindOf(step)?.parts ?? [];
  const beams = beamsOf(step);
  if (!names.length) return [{ at: 0, name: step.label, beams, linked: false }];
  return names.map((name, at) => ({ at, name, beams: beams.slice(at, at + 1), linked: true }));
}

/** Whether its parameters are shown: one click on it opens them, the next closes them. */
function isOpen(step: Step, part: { at: number; linked: boolean }) {
  return step.id === state.value?.selected && (!part.linked || part.at === state.value.part);
}

/** The parameters, measurements, planes and points of earlier steps it uses; not what the joint works out by itself. */
function usesOf(step: Step) {
  const inside = state.value?.design.parameters.filter((one) => !one.exposed).map((one) => one.name) ?? [];
  return (state.value?.uses[step.id] ?? []).filter((name) => !inside.includes(name));
}

/** One card of the timeline: planes, a processing of the joint started from, or a step's (of a pair, one of the two). */
interface Card {
  key: string;
  name: string;
  uses: string[];
  /** How much of the joint there is up to it: processings of the joint started from, and steps */
  made: number;
  steps: number;
  /** Whether the timeline can be shown up to it: not to the half of a pair */
  stop: boolean;
  beam?: string | null;
  planes?: PlanesCard;
  step?: Step;
  part: { at: number; name: string; beams: string[]; linked: boolean };
  index: number;
  /** The first of its step's cards: a step dragged here goes before it */
  first: boolean;
}

const cards = computed<Card[]>(() => {
  const view = state.value;
  if (!view) return [];
  const found: Card[] = [];
  const none = { at: 0, name: "", beams: [], linked: false };
  const planesBefore = (place: string, rest: Pick<Card, "made" | "steps" | "stop" | "index" | "first">) => {
    for (const planes of view.planes.filter((one) => one.before === place)) {
      found.push({ key: planes.id, name: planes.title, uses: planes.uses, beam: planes.beam, planes, part: none, ...rest, first: rest.first && !found.some((card) => card.first && card.index === rest.index) });
    }
  };
  const processings = view.base?.processings ?? [];
  processings.forEach((one, at) => {
    planesBefore(one.id, { made: at, steps: 0, stop: true, index: -1, first: false });
    const uses = view.madeFrom[one.id] ? [view.madeFrom[one.id]] : [];
    found.push({ key: one.id, name: one.label, uses, made: at + 1, steps: 0, stop: true, beam: one.beam, part: none, index: -1, first: false });
  });
  steps.value.forEach((step, index) => {
    for (const part of partsOf(step)) {
      const key = `${step.id}:${part.at}`;
      planesBefore(key, { made: processings.length, steps: index, stop: part.at === 0, index, first: part.at === 0 });
      const own = view.planes.some((one) => one.before === key);
      const last = !part.linked || part.at === 1;
      const uses = usesOf(step);
      if (view.madeFrom[key] && !uses.includes(view.madeFrom[key])) uses.push(view.madeFrom[key]);
      found.push({ key, name: part.name, uses, made: processings.length, steps: index + 1, stop: last, step, part, index, first: part.at === 0 && !own });
    }
  });
  return found;
});

// ---- the bar between the cards: slid back, the joint is shown as far as it is made there

const list = ref<HTMLElement | null>(null);
const handle = ref<{ focus(): void } | { focus(): void }[] | null>(null);
/** Where it is being slid to, until the bridge says it is there. */
const sliding = ref<number | null>(null);
/** How many cards are before it. */
const bar = computed(() => {
  if (sliding.value !== null) return sliding.value;
  const at = state.value?.at;
  if (at === "start") return 0;
  const found = at ? cards.value.findIndex((card) => card.key === at) : -1;
  return found < 0 ? cards.value.length : found + 1;
});
watch(() => state.value?.at, () => {
  if (!grabbed) sliding.value = null;
});

let grabbed = false;
let asking = false;
let wanted: number | null = null;

/** Shows the joint up to a place between two cards, and what the card before it does. */
async function slideTo(place: number) {
  if (place === bar.value) return;
  sliding.value = place;
  wanted = place;
  void nextTick(() => list.value?.querySelectorAll("[data-card]")[Math.max(0, place - 1)]?.scrollIntoView({ inline: "nearest", block: "nearest" }));
  if (asking) return; // the last place wanted is asked for when the answer is there
  asking = true;
  while (wanted !== null) {
    const card = cards.value[wanted - 1];
    const data = card && { id: card.step ? card.step.id : card.key, part: card.part.at };
    const whole = wanted === cards.value.length;
    const at = card ? { at: card.key, made: card.made, steps: card.steps } : { at: "start", made: 0, steps: 0 };
    wanted = null;
    if (!(await send("slide", whole ? data : { ...at, ...data }))) sliding.value = null;
  }
  asking = false;
}

const stops = computed(() => [0, ...cards.value.flatMap((card, place) => (card.stop ? [place + 1] : []))]);

function slideBy(step: number) {
  const next = stops.value[stops.value.indexOf(bar.value) + step];
  if (next === undefined) return;
  void slideTo(next);
  void nextTick(() => (Array.isArray(handle.value) ? handle.value[0] : handle.value)?.focus());
}

function grab() {
  grabbed = true;
  window.addEventListener("pointermove", follow);
  window.addEventListener("pointerup", release);
  window.addEventListener("pointercancel", release);
}

function follow(event: PointerEvent) {
  const middles = [...(list.value?.querySelectorAll("[data-card]") ?? [])].map((card) => {
    const box = card.getBoundingClientRect();
    return box.left + box.width / 2;
  });
  const place = middles.filter((middle) => middle < event.clientX).length;
  const distance = (stop: number) => Math.abs(stop - place);
  void slideTo(stops.value.reduce((best, stop) => (distance(stop) < distance(best) ? stop : best)));
}

function release() {
  grabbed = false;
  window.removeEventListener("pointermove", follow);
  window.removeEventListener("pointerup", release);
  window.removeEventListener("pointercancel", release);
}
onBeforeUnmount(release);

function status(step: Step) {
  return state.value?.status[step.id] ?? "ok";
}

function tooltip(step: Step, place: number) {
  const kind = state.value?.vocabulary.stepKinds[step.kind]?.label ?? step.kind;
  const error = state.value?.errors[step.id];
  const notes: Record<string, string> = {
    inactive: "Did nothing: its condition is false",
    not_reached: "Not run: an earlier step failed",
    skipped: "Suppressed",
  };
  const note = error ?? notes[status(step)] ?? "";
  return `${place + 1}. ${kind}: ${step.label}${note ? `\n${note}` : ""}\nDrag to reorder`;
}

function dragStart(event: DragEvent, what: string) {
  dragging.value = what;
  event.dataTransfer?.setData("text/plain", what);
  if (event.dataTransfer) event.dataTransfer.effectAllowed = "move";
}

function dragEnd() {
  dragging.value = null;
  gap.value = null;
}

function dragOver(_event: DragEvent, index: number) {
  if (dragging.value) gap.value = index;
}

function dragOverStep(event: DragEvent, index: number) {
  if (!dragging.value) return;
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
  gap.value = event.clientX > box.left + box.width / 2 ? index + 1 : index;
}

function drop() {
  const what = dragging.value;
  const at = gap.value;
  dragEnd();
  if (what === null || at === null) return;
  const from = steps.value.findIndex((step) => step.id === what);
  if (from < 0) return;
  const to = at > from ? at - 1 : at;
  if (to !== from) send("move_step", { id: what, to });
}
</script>
