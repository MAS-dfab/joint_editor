<template>
  <Teleport v-if="bridge && bridge.module" to="body">
    <JointBar />
    <aside v-if="state" class="jd-theme jd-column">
      <div class="jd-column-head">
        <strong :class="{ 'jd-as-written': !designer.file.looking }" :title="state.base?.help">{{ title }}</strong>
        <button type="button" class="jd-slash" @click="fold">{{ folded ? "parameters" : "hide" }}</button>
      </div>
      <div v-if="!folded" class="jd-scroll">
        <!-- one thing at a time: while a step is open, only that step -->
        <BasePanel v-if="state.base && !step" />
        <SetupPanel v-else-if="!step" />
        <template v-if="!designer.file.looking && !step">
          <button type="button" class="jd-slash jd-own-numbers" @click="own = !own">{{ own ? "hide my_parameters" : "my_parameters" }}</button>
          <ParametersPanel v-if="own" />
        </template>
        <div v-if="state.selected" ref="chosen" class="jd-chosen"><StepPanel /></div>
      </div>
    </aside>

    <section ref="dock" class="jd-theme jd-dock">
      <div class="jd-dock-head">
        <FixtureStrip v-if="bridge.fixtures.list.length" :fixtures="bridge.fixtures" />
        <div v-if="designer.codeMode" class="jd-modes" role="radiogroup" aria-label="Mode">
          <button type="button" role="radio" class="jd-fixture" :aria-checked="noCode" :disabled="bridge.mode === 'code'" :title="noCodeHelp" @click="toNoCode">no-code</button>
          <button type="button" role="radio" class="jd-fixture" :aria-checked="!noCode" title="Work on the joint's code" @click="toCode">code</button>
        </div>
      </div>
      <div v-if="designer.notice" class="jd-banner jd-banner-bad" role="alert">
        <span>{{ designer.notice }}</span>
        <button class="jd-tool" title="Dismiss" @click="designer.notice = null"><X class="size-4" /></button>
      </div>
      <div v-if="refusal" class="jd-banner" role="alert">
        <Lock class="size-4" />
        <span>{{ refusal }} Going back drops all your changes to the code; Undo in the editor brings them back.</span>
        <button class="jd-button" @click="refusal = null">Keep my code</button>
        <button class="jd-button jd-primary" @click="drop">Drop my changes</button>
      </div>
      <div v-else-if="!noCode && bridge.mode !== 'code'" class="jd-banner">
        <Lock class="size-4" />
        <span>{{ bridge.module }} was edited by hand, so its steps are not shown.</span>
        <button v-if="!designer.codeMode" class="jd-button" title="Takes changed numbers along; asks first if anything else was changed" @click="toNoCode">back to the steps</button>
      </div>
      <div v-else-if="noCode && !state" class="jd-banner">
        <span>The timeline could not be run; see the code's problems.</span>
      </div>
      <TimelinePanel />
    </section>
  </Teleport>
</template>

<script setup lang="ts">
/** All of it, around the view: the joint's panels on the left, the Fixtures and the timeline
 * along the bottom. Over code without a timeline, or edited by hand, only the Fixtures. */
import { Lock, X } from "lucide-vue-next";
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

import BasePanel from "./BasePanel.vue";
import FixtureStrip from "./FixtureStrip.vue";
import JointBar from "./JointBar.vue";
import ParametersPanel from "./ParametersPanel.vue";
import SetupPanel from "./SetupPanel.vue";
import { designer, selectedStep, send } from "./state";
import StepPanel from "./StepPanel.vue";
import TimelinePanel from "./TimelinePanel.vue";

/** Below this the column would cover the joint, so it starts folded. */
const NARROW = 800;

const bridge = computed(() => designer.bridge);
const state = computed(() => designer.state);
const step = computed(() => selectedStep());

const width = ref(window.innerWidth);
/** Whether the numbers one named oneself are open. */
const own = ref(false);
const chosen = ref<HTMLElement | null>(null);
const title = computed(() => {
  const joint = designer.file.looking && designer.bridge?.library.find((one) => one.joint === state.value?.base?.joint);
  return joint ? joint.title : state.value?.design.name;
});
const folded = ref(window.innerWidth < NARROW);
/** Whether it was folded or opened by hand: then it stays so. */
let byHand = false;
/** Why the code can't go back to no-code as it is, while that is being asked about. */
const refusal = ref<string | null>(null);

const noCode = computed(() => bridge.value?.mode === "timeline" && !bridge.value.asCode);
const noCodeHelp = computed(() =>
  bridge.value?.mode === "code" ? "This joint was written by hand, so it has no steps to edit" : "Build the joint from steps; the code is written for you",
);

function fold() {
  byHand = true;
  folded.value = !folded.value;
}

async function toNoCode() {
  if (noCode.value) return;
  const answer = await send("back_to_timeline");
  refusal.value = answer?.notice ?? null;
  if (answer) designer.notice = null;
}

function toCode() {
  refusal.value = null;
  void send("to_code");
}

function drop() {
  refusal.value = null;
  void send("back_to_timeline", { drop: true });
}

// Selecting a step is asking to see it.
watch(
  () => state.value?.selected,
  (selected) => {
    if (!selected) return;
    folded.value = false;
    void nextTick(() => chosen.value?.scrollIntoView({ block: "nearest" }));
  },
);
watch(
  [() => bridge.value?.mode, () => bridge.value?.module],
  () => {
    refusal.value = null;
  },
);
// A joint's own parameters are what one came to change: open, if it has any.
watch([() => bridge.value?.module, () => Boolean(state.value)], () => {
  own.value = state.value?.design.parameters.some((one) => one.exposed) ?? false;
}, { immediate: true });
watch(
  () => Boolean(state.value),
  (on) => {
    document.documentElement.classList.toggle("jd-on-timeline", on);
  },
  { immediate: true },
);

// What is drawn above the dock stands on it (overlay.css, panels.css).
const dock = ref<HTMLElement | null>(null);
const measure = () => {
  const height = dock.value?.offsetHeight ?? 0;
  document.documentElement.style.setProperty("--je-dock", height ? `${height + 4}px` : "0px");
};
const observer = new ResizeObserver(measure);
watch(dock, (element, before) => {
  if (before) observer.unobserve(before);
  if (element) observer.observe(element);
  else measure();
});

const resized = () => {
  width.value = window.innerWidth;
  // The page can load before its tab has a size, so what it started with says little.
  if (!byHand && width.value >= NARROW) folded.value = false;
};
const typing = (target: EventTarget | null) =>
  target instanceof HTMLElement && target.matches("input:not([type=range]):not([type=checkbox]), textarea, select");
const keyed = (event: KeyboardEvent) => {
  if (!state.value || !(event.ctrlKey || event.metaKey) || typing(event.target)) return;
  const key = event.key.toLowerCase();
  const action = key === "y" || (key === "z" && event.shiftKey) ? "redo" : key === "z" ? "undo" : null;
  if (!action) return;
  event.preventDefault();
  event.stopPropagation();
  void send(action);
};
onMounted(() => {
  window.addEventListener("resize", resized);
  window.addEventListener("keydown", keyed, true);
});
onBeforeUnmount(() => {
  window.removeEventListener("resize", resized);
  window.removeEventListener("keydown", keyed, true);
  observer.disconnect();
});
</script>
