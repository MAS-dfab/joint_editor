<template>
  <div class="jd-picker">
    <div class="jd-picker-row">
      <select v-if="!picking && type === 'direction'" class="jd-grow" :title="help" :value="modelValue" @change="pick(($event.target as HTMLSelectElement).value)">
        <option v-for="option in directions" :key="option.value" :value="option.value">{{ option.label }}</option>
      </select>
      <div v-else-if="!picking" class="jd-segments jd-grow" role="group" :title="help">
        <button
          v-for="group in groups"
          :key="group.label"
          type="button"
          :aria-pressed="group === opened"
          :class="{ 'jd-picked': group === opened }"
          @click="chosen = group.label"
        >
          <span class="jd-swatch" :style="{ background: group.color }" />{{ group.label }}
        </button>
      </div>
      <div v-else class="jd-picker-button jd-picking" role="status">
        <span class="jd-picker-text">
          <small>Click in the view{{ shiftHint }} · Esc stops</small>
          {{ designer.picking?.label || "…" }}
        </span>
      </div>
      <button
        type="button"
        class="jd-icon-button jd-pick-button"
        :class="{ 'jd-picked': picking }"
        :aria-pressed="picking"
        :title="picking ? 'Stop picking (Esc)' : 'Pick it in the view'"
        @click="picking ? stopPicking() : startPicking({ stepId, field, type })"
      >
        <Crosshair class="size-4" />
      </button>
    </div>
    <div v-if="!picking && opened && type !== 'direction'" class="jd-segments jd-picker-options" role="radiogroup" @mouseleave="hover(null)">
      <button
        v-for="option in opened.options"
        :key="option.value"
        type="button"
        role="radio"
        :aria-checked="option.value === modelValue"
        :class="{ 'jd-picked': option.value === modelValue }"
        :title="option.label"
        @mouseenter="hover(option.value)"
        @click="pick(option.value)"
      >
        {{ SHORT[option.label] ?? option.label }}
      </button>
    </div>
    <small v-if="!current && (modelValue || !optional)" class="jd-error">{{ modelValue ? `${modelValue} is not there any more: choose another` : "Choose one" }}</small>
  </div>
</template>

<script setup lang="ts">
/** Picks what a step's reference field names: a beam's side, axis or axis end, the joint, a
 * world axis, or a plane or point made earlier - each beam's in its colour. Pointing at an
 * option highlights it in the view. */
import { Crosshair } from "lucide-vue-next";
import { computed, ref, watch } from "vue";

import { isPicking, startPicking, stopPicking } from "./picking";
import { designer, hover, roleColor } from "./state";

const MADE_COLOR = "#7e57c2";

const props = defineProps<{
  modelValue: string;
  stepId: string;
  /** The field's key, to pick it in the view */
  field: string;
  help?: string;
  /** The field's type: plane, point, pivot, place, direction or axis */
  type: string;
  /** Whether it can be left open */
  optional?: boolean;
}>();
const emit = defineEmits<{ pick: [value: string] }>();

/** The beam (or other group) whose sides are shown: the chosen one's, until another is clicked. */
const chosen = ref<string | null>(null);
/** The sides' names as SidePicker has them */
const SHORT: Record<string, string> = { "Reference side": "Ref", "Front side": "Front", "Opposite side": "Opp", "Back side": "Back", "Outer side": "Outer", "End at the joint": "End", "Far end": "Far end" };
const picking = computed(() => isPicking(props.stepId, props.field));
const shiftHint = computed(() => (props.type === "direction" || props.type === "axis" ? " (Shift: a beam's axis)" : ""));

interface Option {
  value: string;
  label: string;
}

/** What each type of field accepts, as the references' types ("axis": a direction). */
const ACCEPTS: Record<string, string[]> = {
  plane: ["plane"],
  point: ["point"],
  pivot: ["point"],
  place: ["plane", "point"],
  direction: ["axis", "plane"],
  axis: ["axis", "plane"],
};

const groups = computed(() => {
  const state = designer.state;
  const accepted = ACCEPTS[props.type] ?? ["plane"];
  const isDirection = props.type === "direction" || props.type === "axis";
  const options = (state?.references[props.stepId] ?? []).filter(([, , type]) => accepted.includes(type));
  const named = ([value, label, type]: [string, string, string]): Option => {
    const text = label.includes(": ") ? label.split(": ").slice(1).join(": ") : label;
    return { value, label: isDirection && type === "plane" ? `${text}: its normal` : text };
  };
  const result: { label: string; color: string; options: Option[] }[] = [];
  if (props.type === "pivot") {
    result.push({ label: "This plane", color: MADE_COLOR, options: [{ value: "nearest", label: "Its point nearest the joint" }] });
  }
  const joint = options.filter(([value]) => value === "joint").map(named);
  if (joint.length) result.push({ label: "Joint", color: "#eb6834", options: joint });
  for (const role of state?.design.roles ?? []) {
    const mine = options.filter(([value]) => value.startsWith(`${role}.`)).map(named);
    if (mine.length) result.push({ label: role, color: roleColor(role), options: mine });
  }
  if (isDirection) {
    result.push({
      label: "World",
      color: "#888",
      options: ["x", "y", "z"].map((axis) => ({ value: `world.${axis}`, label: `World ${axis.toUpperCase()}` })),
    });
  }
  const made = options.filter(([value]) => value.startsWith("@")).map((option) => {
    const { value, label } = named(option);
    return { value, label: `${label}  (${value.slice(1)})` };
  });
  if (made.length) result.push({ label: "Made before", color: MADE_COLOR, options: made });
  return result;
});

/** Which way a plane is moved: a short list. Another one, picked in the view, joins it. */
const directions = computed<Option[]>(() => {
  const usual = [
    { value: "-normal", label: "into the beam" },
    { value: "normal", label: "out of the beam" },
    ...(designer.state?.design.roles ?? []).map((role) => ({ value: `${role}.axis`, label: `along ${role}` })),
  ];
  const picked = usual.some((one) => one.value === props.modelValue) ? null : current.value;
  return picked ? [...usual, { value: props.modelValue, label: `${picked.group}, ${picked.label}` }] : usual;
});

const current = computed(() => {
  if (props.type === "direction" && ["normal", "-normal"].includes(props.modelValue)) return { group: "", label: "", color: "" };
  for (const group of groups.value) {
    const option = group.options.find((o) => o.value === props.modelValue);
    if (option) return { group: group.label, label: option.label, color: group.color };
  }
  return null;
});

const opened = computed(() => groups.value.find((group) => group.label === (chosen.value ?? current.value?.group)) ?? groups.value[0]);

watch(() => [props.stepId, props.modelValue], () => (chosen.value = null));

function pick(value: string) {
  hover(null);
  if (value !== props.modelValue) emit("pick", value);
}
</script>
