<template>
  <div v-if="state" class="jd-panel">
    <ul class="jd-parameters">
      <li
        v-for="(parameter, index) in state.design.parameters"
        v-show="parameter.exposed || workedOut || error(parameter.name) || selected === `param:${parameter.name}`"
        :key="index"
        class="jd-parameter"
        :class="{ 'jd-parameter-error': error(parameter.name), 'jd-parameter-selected': selected === `param:${parameter.name}` }"
        @focusin="selected = `param:${parameter.name}`"
      >
        <div class="jd-row">
          <TextField class="jd-name" :model-value="parameter.name" mono title="Its name: a Python name" @commit="set(index, 'name', $event)" />
          <span class="jd-equals">=</span>
          <TextField
            class="jd-grow"
            :model-value="parameter.expression"
            :invalid="Boolean(error(parameter.name))"
            mono
            :title="EXPRESSION_HELP"
            @commit="set(index, 'expression', $event)"
          />
          <span v-if="shownValue(parameter)" class="jd-value" title="Its value on the test beams">{{ shownValue(parameter) }}</span>
        </div>
        <p v-if="error(parameter.name)" class="jd-error">{{ error(parameter.name) }}</p>
        <ParameterSlider
          v-if="parameter.kind !== 'bool' && isNumber(parameter)"
          :parameter="parameter"
          @set="(field, value) => set(index, field, value)"
          @slide="(value) => send('set_parameter', { index, field: 'expression', value, merge: `slide:${index}` })"
        />
        <div class="jd-row jd-row-small">
          <select :value="parameter.kind" title="What it is: the docstring's type" @change="set(index, 'kind', ($event.target as HTMLSelectElement).value)">
            <option v-for="(label, key) in state.vocabulary.parameterKinds" :key="key" :value="key">{{ label }}</option>
          </select>
          <label class="jd-check" title="An argument of the joint's constructor, saved with it - or a value worked out inside the joint">
            <input type="checkbox" :checked="parameter.exposed" @change="set(index, 'exposed', ($event.target as HTMLInputElement).checked)" />
            Argument
          </label>
          <span class="jd-grow" />
          <button title="Up" :disabled="index === 0" @click="send('move_parameter', { index, delta: -1 })"><ChevronUp class="size-3.5" /></button>
          <button title="Down" :disabled="index === state.design.parameters.length - 1" @click="send('move_parameter', { index, delta: 1 })"><ChevronDown class="size-3.5" /></button>
          <button class="jd-danger" title="Delete" @click="send('remove_parameter', { index })"><Trash2 class="size-3.5" /></button>
        </div>
        <TextField class="jd-description" :model-value="parameter.description" placeholder="What it is, for the docstring" @commit="set(index, 'description', $event)" />
      </li>
    </ul>
    <div class="jd-actions">
      <button v-if="hidden" class="jd-slash" title="Those that are worked out inside the joint, not set from outside" @click="workedOut = !workedOut">{{ workedOut ? "less" : `${hidden} more` }}</button>
      <button class="jd-slash" title="A name and a value, as in Python: use the name in any field" @click="send('add_parameter', { kind: 'number' })">add a parameter</button>
    </div>
    <div v-if="measurements.length" class="jd-measurements">
      <span>Measured in the timeline, for the steps after them:</span>
      <ul>
        <li v-for="item in measurements" :key="item.name" :title="`${item.label}: step ${item.number}`" @click="send('select', { id: item.id })">
          <code>{{ item.name }}</code>
          <span class="jd-value">{{ item.value }}</span>
        </li>
      </ul>
    </div>
    <details class="jd-help">
      <summary>What an expression can use</summary>
      <p>Numbers, <code>+ - * / ** ( )</code>, comparisons, <code>and or not</code>, <code>a if test else b</code>, other parameters, and:</p>
      <dl>
        <template v-for="(text, key) in state.vocabulary.measurements" :key="key">
          <dt><code>{{ state.design.roles[0] }}.{{ key }}</code></dt>
          <dd>{{ text }}</dd>
        </template>
        <dt><code>angle</code></dt>
        <dd>the angle between the first two beams, in degrees</dd>
        <dt><code>distance_1</code>…</dt>
        <dd>a measurement (Distance, Angle) made by an earlier step of the timeline</dd>
        <template v-for="(text, key) in state.vocabulary.functions" :key="key">
          <dt><code>{{ key }}()</code></dt>
          <dd>{{ text }}</dd>
        </template>
      </dl>
    </details>
  </div>
</template>

<script setup lang="ts">
import { ChevronDown, ChevronUp, Trash2 } from "lucide-vue-next";
import { computed, ref } from "vue";

import ParameterSlider from "./ParameterSlider.vue";
import { designer, send, type Parameter } from "./state";
import TextField from "./TextField.vue";

const EXPRESSION_HELP = "A number, or an expression using other parameters and the beams' sizes: main_beam.width / 2";

const state = computed(() => designer.state);

/** The timeline's measurements: their names can be used in later steps' expressions. */
const measurements = computed(() => {
  const current = state.value;
  if (!current) return [];
  return current.design.steps
    .map((step, index) => ({ step, number: index + 1 }))
    .filter(({ step }) => current.vocabulary.stepKinds[step.kind]?.makes === "number")
    .map(({ step, number }) => ({
      id: step.id,
      name: String(step.fields.name),
      label: step.label,
      number,
      value: current.results[step.id] ?? "–",
    }));
});
const selected = ref<string | null>(null);
/** Whether those that nobody sets, because the joint works them out, are shown too. */
const workedOut = ref(false);
const hidden = computed(() => state.value?.design.parameters.filter((parameter) => !parameter.exposed).length ?? 0);

/** Not an expression: only a number has a slider. */
function isNumber(parameter: Parameter) {
  return parameter.expression.trim() !== "" && Number.isFinite(Number(parameter.expression));
}

function error(name: string) {
  return state.value?.errors[`param:${name}`];
}

function shownValue(parameter: Parameter) {
  const value = state.value?.values[parameter.name];
  return value !== undefined && value !== parameter.expression.trim() ? `= ${value}` : "";
}

function set(index: number, field: string, value: unknown) {
  send("set_parameter", { index, field, value });
}
</script>
