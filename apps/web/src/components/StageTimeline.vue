<script setup lang="ts">
import { computed } from "vue";
import type { Phase } from "../types/api";

const props = defineProps<{
  phases: Phase[];
  activePhaseCode?: string;
  keyFrames: Record<string, number>;
}>();

const emit = defineEmits<{
  selectPhase: [phase: Phase];
}>();

const durationMs = computed(() => Math.max(...props.phases.map((phase) => phase.end_time_ms), 1));

function leftOffset(phase: Phase): string {
  return `${(phase.start_time_ms / durationMs.value) * 100}%`;
}

function phaseWidth(phase: Phase): string {
  const width = ((phase.end_time_ms - phase.start_time_ms) / durationMs.value) * 100;
  return `${Math.max(width, 5)}%`;
}
</script>

<template>
  <section class="panel stage-panel">
    <div class="panel-heading compact">
      <div>
        <h2>阶段时间轴</h2>
        <p>点击阶段同步中间骨架帧</p>
      </div>
      <span>关键帧：{{ Object.values(props.keyFrames).join(" / ") }}</span>
    </div>

    <div class="timeline-track">
      <button
        v-for="phase in props.phases"
        :key="phase.code"
        class="phase-segment"
        :class="{ active: props.activePhaseCode === phase.code }"
        :style="{ left: leftOffset(phase), width: phaseWidth(phase) }"
        type="button"
        @click="emit('selectPhase', phase)"
      >
        <strong>{{ phase.name }}</strong>
        <span>{{ (phase.start_time_ms / 1000).toFixed(1) }}s - {{ (phase.end_time_ms / 1000).toFixed(1) }}s</span>
      </button>
    </div>
  </section>
</template>
