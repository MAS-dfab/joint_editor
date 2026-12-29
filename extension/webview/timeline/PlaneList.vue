<template>
  <dl v-if="rows.length" class="jd-box">
    <template v-for="row in rows" :key="row.what">
      <dt>{{ row.what }}</dt>
      <dd>
        <span v-for="[ref, name] in row.planes" :key="ref" title="Point at it to see it in the view" @mouseenter="hover(ref)" @mouseleave="hover(null)">{{ name }}</span>
        <small v-if="row.note" class="jd-value">{{ row.note }}</small>
      </dd>
    </template>
  </dl>
</template>

<script setup lang="ts">
/** The planes a lap is made from, by name. */
import { hover, type DesignerState } from "./state";

defineProps<{ rows: DesignerState["box"] }>();
</script>
