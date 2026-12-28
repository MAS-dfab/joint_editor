<template>
  <div v-if="state" class="jd-panel">
    <p v-if="state.error" class="jd-error" role="alert">{{ state.error }}</p>
    <label class="jd-field">
      <span>Class name</span>
      <TextField :model-value="design.name" mono title="The joint's class: a Python name, e.g. NotchedTButtJoint" @commit="setDesign('name', $event)" />
    </label>
    <p v-if="state.topologyWarning" class="jd-warning" role="status">
      <TriangleAlert class="size-4" /> {{ state.topologyWarning }}
    </p>
    <div v-for="(role, index) in design.roles" :key="index" class="jd-row">
      <span class="jd-swatch" :style="{ background: roleColor(role) }" />
      <TextField class="jd-grow" :model-value="role" mono title="The beam's role: a Python name, the joint's argument" @commit="setRole(index, $event)" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { TriangleAlert } from "lucide-vue-next";
import { computed } from "vue";

import { designer, roleColor, send, type Design } from "./state";
import TextField from "./TextField.vue";

const state = computed(() => designer.state);
const design = computed(() => state.value?.design as Design);

function setDesign(field: string, value: unknown) {
  send("set_design", { field, value });
}

function setRole(index: number, value: string) {
  const roles = [...design.value.roles];
  roles[index] = value;
  setDesign("roles", roles);
}
</script>
