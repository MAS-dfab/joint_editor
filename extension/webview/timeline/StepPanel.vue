<template>
  <div v-if="state" class="jd-panel">
    <template v-if="made">
      <header class="jd-step-header">
        <strong class="jd-grow">{{ made.label }}</strong>
        <button class="jd-tool" title="Close: no processing chosen" @click="send('select', null)"><X class="size-4" /></button>
      </header>
      <PlaneList :rows="state.box" />
      <ProcessingValues :processings="state.machining" open />
    </template>
    <template v-else-if="planes">
      <header class="jd-step-header">
        <component :is="STEP_ICONS[planes.kind]" class="size-4 jd-card-muted" />
        <strong>{{ planes.title }}</strong>
        <span v-if="planes.beam" class="jd-card-beam"><span class="jd-swatch" :style="{ background: roleColor(planes.beam) }" />{{ planes.beam }}</span>
        <span class="jd-card-beam jd-grow jd-as-written">{{ planes.label }}</span>
        <button class="jd-tool" title="Close: no plane chosen" @click="send('select', null)"><X class="size-4" /></button>
      </header>
      <p v-if="planes.about" class="jd-note">{{ planes.about }}</p>
      <p v-else class="jd-note">The next processing is made from {{ planes.title === "plane" ? "it" : "them" }}, and it goes where the beams and the joint's parameters put it.</p>
    </template>
    <p v-else-if="!step" class="jd-hint">
      Click a processing along the bottom to see its parameters and the wood it takes.
    </p>
    <template v-else>
      <header class="jd-step-header">
        <component :is="STEP_ICONS[step.kind]" class="size-4" :style="{ color: CATEGORY_COLORS[kind?.category ?? ''] }" />
        <strong :title="kind?.help">{{ kind?.parts.length ? kind.parts[state.part] : kind?.label }}</strong>
        <template v-if="kind?.parts.length">
          <span class="jd-card-beam jd-grow"><span class="jd-swatch" :style="{ background: roleColor(partBeam) }" />{{ partBeam }}</span>
          <button v-if="state.design.topology === 'L'" class="jd-slash" title="The two beams change places" @click="set('beam', step.fields.into)">swap beams</button>
        </template>
        <span v-else-if="calm" class="jd-grow" />
        <TextField v-else class="jd-grow" :model-value="step.label" title="The step's name in the timeline and in the code's comments" @commit="set('label', $event)" />
        <button class="jd-tool" title="Close: no step chosen" @click="send('select', null)"><X class="size-4" /></button>
      </header>
      <p v-if="error" class="jd-error" role="alert">{{ error }}</p>
      <p v-else-if="note" class="jd-note">{{ note }}</p>

      <component :is="FOLDED[section.name] ? 'details' : 'section'" v-for="section in sections" :key="`${step.id} ${section.name}`" class="jd-section">
        <summary v-if="FOLDED[section.name]">
          <template v-if="section.name !== 'More'"><span class="jd-field-label">{{ section.name.toLowerCase() }}</span><PlaneList :rows="state.box" /></template>
          <span class="jd-slash">{{ FOLDED[section.name] }}</span>
        </summary>
        <div class="jd-section-fields">
          <template v-for="field in section.fields" :key="field.key">
            <!-- the beam it applies on -->
            <span v-if="field.type === 'role' && (lap || field.label !== section.name)" class="jd-field-label" :title="field.help">{{ asked(field) }}</span>
            <div v-if="field.type === 'role'" class="jd-segments jd-beams" role="radiogroup" :aria-label="field.label">
              <button
                v-for="role in lap && field.key === 'other' ? state.design.roles.filter((one) => one !== beam) : state.design.roles"
                :key="role"
                type="button"
                role="radio"
                :aria-checked="role === value(field)"
                :class="{ 'jd-picked': role === value(field) }"
                :style="role === value(field) ? { borderColor: roleColor(role), background: `color-mix(in srgb, ${roleColor(role)} 30%, transparent)` } : {}"
                @click="role !== value(field) && set(field.key, role)"
              >
                <span class="jd-swatch" :style="{ background: roleColor(role) }" />
                {{ role }}
              </button>
            </div>

            <div v-else-if="field.type === 'roles'" class="jd-segments jd-beams" role="group" :aria-label="field.label" :title="field.help">
              <button
                v-for="role in state.design.roles"
                :key="role"
                type="button"
                :aria-pressed="chosen(field).includes(role)"
                :class="{ 'jd-picked': chosen(field).includes(role) }"
                :style="chosen(field).includes(role) ? { borderColor: roleColor(role), background: `color-mix(in srgb, ${roleColor(role)} 30%, transparent)` } : {}"
                @click="toggle(field, role)"
              >
                <span class="jd-swatch" :style="{ background: roleColor(role) }" />
                {{ role }}
              </button>
            </div>

            <template v-else-if="field.type === 'tenon'">
              <span class="jd-field-label" :title="field.help">fits</span>
              <div class="jd-segments" role="radiogroup" :aria-label="field.label" :title="field.help">
                <button
                  v-for="tenon in partners"
                  :key="tenon.id"
                  type="button"
                  role="radio"
                  :aria-checked="tenon.id === value(field)"
                  :class="{ 'jd-picked': tenon.id === value(field) }"
                  @click="tenon.id !== value(field) && set(field.key, tenon.id)"
                >
                  <span class="jd-swatch" :style="{ background: roleColor(String(tenon.fields.beam)) }" />
                  {{ tenon.label }}
                </button>
                <button type="button" role="radio" :aria-checked="!value(field)" :class="{ 'jd-picked': !value(field) }" title="With a place and sizes of its own" @click="value(field) && set(field.key, '')">on its own</button>
              </div>
            </template>

            <div v-else-if="field.type === 'side'" class="jd-field">
              <span :title="field.help">{{ asked(field) }}<button v-if="own(field)" type="button" class="jd-slash" @click="set(field.key, '')">as {{ fits?.with }}</button></span>
              <SidePicker :model-value="String(value(field))" :beam="beam" :step-id="step.id" :field="field.key" @pick="set(field.key, $event)" />
            </div>

            <div v-else-if="REFERENCE_TYPES.includes(field.type)" class="jd-field">
              <span :title="field.help">{{ asked(field) }}<button v-if="lap && field.found && value(field)" type="button" class="jd-slash" title="The plane the lap finds itself" @click="set(field.key, '')">its own</button><button v-if="fits && value(field)" type="button" class="jd-slash" @click="set(field.key, '')">as {{ fits.with || "the other beam" }}</button><button v-if="field.instead_of.length && value(field)" type="button" class="jd-slash" title="Give it a depth instead" @click="set(field.key, '')">use a depth</button></span>
              <ReferencePicker :model-value="String(value(field) || planeFound(field))" :step-id="step.id" :field="field.key" :help="field.help" :type="field.type" :optional="field.instead_of.length > 0 || field.found" @pick="set(field.key, $event)" />
            </div>

            <template v-else-if="lap && field.key === 'way'">
              <span class="jd-field-label" :title="field.help">{{ asked(field) }}</span>
              <div class="jd-segments" role="radiogroup" :aria-label="field.label" :title="field.help">
                <button
                  v-for="[option, label] in field.options"
                  :key="option"
                  type="button"
                  role="radio"
                  :aria-checked="option === value(field)"
                  :class="{ 'jd-picked': option === value(field) }"
                  @click="option !== value(field) && set(field.key, option)"
                >
                  {{ label }}
                </button>
              </div>
            </template>

            <fieldset v-else-if="field.type === 'choice'" class="jd-field jd-choice">
              <span :title="field.help">{{ asked(field) }}<button v-if="own(field)" type="button" class="jd-slash" @click="set(field.key, '')">as {{ fits?.with }}</button></span>
              <label v-for="[option, label] in field.options" :key="option" class="jd-check">
                <input type="radio" :name="`${step.id}-${field.key}`" :checked="value(field) === option" @change="set(field.key, option)" />
                {{ label }}
              </label>
            </fieldset>

            <label v-else-if="field.type === 'bool'" class="jd-check">
              <input type="checkbox" :checked="Boolean(value(field))" @change="set(field.key, ($event.target as HTMLInputElement).checked)" />
              {{ asked(field) }}
            </label>

            <label v-else-if="field.type === 'expression'" class="jd-field" :title="field.help">
              <span :title="field.help">{{ asked(field) }}</span>
              <span class="jd-row">
                <TextField
                  class="jd-grow"
                  :model-value="String(value(field))"
                  mono
                  :invalid="!String(value(field)).trim() && !(fits && (fits.with || field.section === 'Place'))"
                  :placeholder="fits?.values[field.key] || 'a number or expression'"
                  :title="EXPRESSION_HELP"
                  @commit="set(field.key, $event)"
                />
                <span v-if="field.unit" class="jd-unit">{{ field.unit }}</span>
                <button v-if="own(field)" type="button" class="jd-slash" @click="set(field.key, '')">as {{ fits?.with }}</button>
              </span>
              <small v-if="worked(field)" class="jd-value">= {{ worked(field) }} {{ field.unit }}</small>
            </label>

            <label v-else class="jd-field">
              <span :title="field.help">{{ asked(field) }}</span>
              <TextField :model-value="String(value(field))" mono :title="field.help || 'A Python name: the property in the code'" @commit="set(field.key, $event)" />
              <small v-if="result" class="jd-result">{{ result }}</small>
            </label>
          </template>
          <template v-if="calm && section.name === 'More'">
            <label class="jd-field">
              <span title="The step's name in the timeline and in the code's comments">on its card</span>
              <TextField :model-value="step.label" @commit="set('label', $event)" />
            </label>
            <StepOrder :step="step" :index="index" :last="state.design.steps.length - 1" @suppress="set('suppressed', !step.suppressed)" />
          </template>
        </div>
      </component>

      <section v-if="state.machining.length" class="jd-section">
        <ProcessingValues :processings="state.machining" />
      </section>

      <div class="jd-actions">
        <StepOrder v-if="!calm" :step="step" :index="index" :last="state.design.steps.length - 1" @suppress="set('suppressed', !step.suppressed)" />
        <button class="jd-danger" title="Delete the step" @click="send('remove_step', { id: step.id })">
          <Trash2 class="size-4" />
          <template v-if="calm">delete</template>
        </button>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { Trash2, X } from "lucide-vue-next";
import { computed } from "vue";

import { CATEGORY_COLORS, STEP_ICONS } from "./icons";
import PlaneList from "./PlaneList.vue";
import ProcessingValues from "./ProcessingValues.vue";
import ReferencePicker from "./ReferencePicker.vue";
import SidePicker from "./SidePicker.vue";
import { designer, roleColor, selectedStep, send, type FieldSpec } from "./state";
import StepOrder from "./StepOrder.vue";
import TextField from "./TextField.vue";

const REFERENCE_TYPES = ["plane", "point", "pivot", "place", "direction", "axis"];

const EXPRESSION_HELP =
  "A number, or an expression: parameters (mill_depth), measurements made before (distance_1), beam sizes (main_beam.width, .height, .side_depth), angle, + - * / ( ), min(), max(), sqrt(), sin() (degrees)";

const state = computed(() => designer.state);
const step = computed(() => selectedStep());
/** The processing of the existing joint that is selected, if one is. */
const made = computed(() => state.value?.base?.processings.find((one) => one.id === state.value?.selected));
/** The planes of a processing, if their card is selected. */
const planes = computed(() => state.value?.planes.find((one) => one.id === state.value?.selected));
const index = computed(() => state.value?.design.steps.findIndex((s) => s.id === step.value?.id) ?? -1);
const kind = computed(() => (step.value ? state.value?.vocabulary.stepKinds[step.value.kind] : undefined));
const partBeam = computed(() => String(step.value?.fields[state.value?.part ? "into" : "beam"] ?? ""));
const beam = computed(() => String(step.value?.fields.beam ?? ""));
/** What a mortise or notch can fit: the tenons or steps made before it, on another beam. */
const partners = computed(() => state.value?.design.steps.slice(0, index.value).filter((one) => one.kind === kind.value?.fits && one.fields.beam !== beam.value) ?? []);
/** The selected mortise or notch: what it fits, or that it is on its own (as the design says: the joint may still be running). */
const fits = computed(() => {
  const named = kind.value?.fields.find((field) => field.type === "tenon");
  if (!named) return null;
  const partner = state.value?.design.steps.find((one) => one.id === step.value?.fields[named.key]);
  return { with: partner?.label ?? "", values: state.value?.fits?.values ?? {} };
});
const error = computed(() => (step.value ? state.value?.errors[step.value.id] : undefined));

const note = computed(() => {
  const status = step.value ? state.value?.status[step.value.id] : undefined;
  if (status === "inactive") return "It does nothing now: its condition is false.";
  if (status === "not_reached") return "Not run: an earlier step failed.";
  if (status === "skipped") return "Suppressed: left out of the code.";
  return "";
});

/** The fields, by section, in their order. A plane made from another plane can't be tilted (no axis). */
const sections = computed(() => {
  let fields = kind.value?.fields ?? [];
  if (step.value?.kind === "plane" && String(step.value.fields.base ?? "").startsWith("@")) {
    fields = fields.filter((field) => field.key !== "tilt");
  }
  if (state.value?.design.roles.length === 2 && !lap.value) {
    fields = fields.filter((field) => field.key !== "other"); // there is only one other beam
  }
  // another way to draw the step: only where a joint uses it, and then without what it stands in for
  const unused = fields.filter((field) => field.instead_of.length && value(field)).flatMap((field) => field.instead_of);
  // a plane can also be chosen here, once there is one made before
  const planes = state.value?.references[step.value?.id ?? ""]?.some(([ref, , type]) => type === "plane" && ref.startsWith("@"));
  fields = fields.filter((field) => !unused.includes(field.key) && (!field.instead_of.length || value(field) || (planes && field.type === "plane")) && (!field.only_with || step.value?.fields[field.only_with]));
  if (kind.value?.parts.length) {
    fields = fields.filter((field) => field.type !== "role"); // each of its two nodes says its beam
  }
  const result: { name: string; fields: FieldSpec[] }[] = [];
  for (const field of fields) {
    const name = fits.value?.with && ["Place", "Size"].includes(field.section) ? "Place and sizes" : field.section || "Settings";
    let section = result.find((s) => s.name === name);
    if (!section) result.push((section = { name, fields: [] }));
    section.fields.push(field);
  }
  return result;
});

/** The sections that open with a click, and what to click. */
const FOLDED: Record<string, string> = { More: "more", "Six planes": "change", "Place and sizes": "change" };

/** The selected lap or pocket, if it goes down to a plane: its panel is in plain words. */
const lap = computed(() => (step.value ? state.value?.lap : null));

/** The plane a lap or notch finds itself, where none is chosen for the field. */
function planeFound(field: FieldSpec): string {
  const [what, place] = ({ start: ["top", 0], wall_a: ["walls", 0], wall_b: ["walls", 1] } as Record<string, [string, number]>)[field.key] ?? ["", 0];
  if (fits.value) return fits.value.values[field.key] ?? "";
  return (lap.value && state.value?.box.find((row) => row.what === what)?.planes[place]?.[0]) || "";
}

/** Only what defines the step is in sight, in plain words; the rest is under "more". So far: a plane that is moved. */
const calm = computed(() => kind.value?.category === "geometry" && kind.value.fields.some((field) => field.section === "More"));

/** What a field is called: as in the code, or where the panel is calm, as one would ask for it. */
function asked(field: FieldSpec) {
  if (lap.value) return { beam: "in beam", other: "with beam" }[field.key] ?? field.label.toLowerCase();
  if (fits.value) return field.label.toLowerCase();
  if (!calm.value) return field.name;
  const along = field.key === "distance" ? String(step.value?.fields.along) : "";
  return { "-normal": "into the beam by", normal: "out of the beam by" }[along] ?? field.label.toLowerCase();
}

/** Whether a mortise or notch that fits something has this value of its own instead. */
function own(field: FieldSpec) {
  return Boolean(fits.value?.with && step.value?.fields[field.key]);
}

function value(field: FieldSpec) {
  const theirs = fits.value && ["side", "choice"].includes(field.type) ? fits.value.values[field.key] : "";
  const found = lap.value && (field.key === "other" || field.key === "way") ? lap.value[field.key] : theirs;
  return step.value?.fields[field.key] || found || (step.value?.fields[field.key] ?? "");
}

/** The beams a "roles" field names. */
function chosen(field: FieldSpec): string[] {
  const roles = value(field);
  return Array.isArray(roles) ? roles : [];
}

/** Adds a beam to a "roles" field, or takes it out (one stays: an anchor is on a beam). */
function toggle(field: FieldSpec, role: string) {
  const roles = chosen(field);
  const next = roles.includes(role) ? roles.filter((r) => r !== role) : state.value!.design.roles.filter((r) => r === role || roles.includes(r));
  if (next.length) set(field.key, next);
}

/** What the step made, for a measurement or a point: "= 100 mm", "at 0.0, 50.0, 0.0". */
const result = computed(() => {
  const id = step.value?.id;
  if (!id || !state.value) return "";
  const made = kind.value?.makes;
  if (made === "number" && state.value.results[id] !== undefined) {
    return `= ${state.value.results[id]}${step.value?.kind === "angle" ? "°" : " mm"}, used by name in later steps' expressions`;
  }
  if (made === "point" && state.value.points[id] !== undefined) return `at ${state.value.points[id]}`;
  return "";
});

/** What an expression came to in the preview, unless it is that number already. */
function worked(field: FieldSpec) {
  const result = step.value ? state.value?.stepValues[step.value.id]?.[field.key] : undefined;
  if (result === undefined || Number(value(field)) === Number(result)) return "";
  return result;
}

function set(field: string, value: unknown) {
  if (!step.value) return;
  send("set_step", { id: step.value.id, field, value });
}
</script>
