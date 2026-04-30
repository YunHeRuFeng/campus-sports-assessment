<script setup lang="ts">
import { AlertTriangle, CheckCircle2, FileText, Loader2, RefreshCw } from "lucide-vue-next";
import { computed } from "vue";
import type { AnalysisTask } from "../types/api";

const props = defineProps<{
  task?: AnalysisTask | null;
}>();

const emit = defineEmits<{
  retry: [];
  openReport: [];
}>();

const statusText = computed(() => {
  if (!props.task) {
    return "未创建";
  }
  return {
    pending: "等待队列",
    processing: "分析中",
    succeeded: "已完成",
    failed: "分析失败"
  }[props.task.status];
});

const steps = [
  { label: "视频读取", threshold: 15 },
  { label: "姿态关键点", threshold: 45 },
  { label: "阶段识别", threshold: 70 },
  { label: "评分报告", threshold: 100 }
];
</script>

<template>
  <section class="panel task-card">
    <div class="panel-heading">
      <div>
        <h2>分析任务状态</h2>
        <p>任务进度与错误信息</p>
      </div>
      <span class="status-badge" :class="props.task?.status ?? 'idle'">
        <Loader2 v-if="props.task?.status === 'processing'" :size="14" class="spin" aria-hidden="true" />
        <CheckCircle2 v-else-if="props.task?.status === 'succeeded'" :size="14" aria-hidden="true" />
        <AlertTriangle v-else-if="props.task?.status === 'failed'" :size="14" aria-hidden="true" />
        {{ statusText }}
      </span>
    </div>

    <div class="progress-block">
      <div class="progress-meta">
        <span>{{ props.task?.id ?? "暂无任务" }}</span>
        <strong>{{ props.task?.progress ?? 0 }}%</strong>
      </div>
      <div class="progress-track">
        <div class="progress-fill" :style="{ width: `${props.task?.progress ?? 0}%` }" />
      </div>
    </div>

    <div class="task-steps">
      <span
        v-for="step in steps"
        :key="step.label"
        :class="{ done: (props.task?.progress ?? 0) >= step.threshold }"
      >
        {{ step.label }}
      </span>
    </div>

    <p v-if="props.task?.status === 'failed'" class="task-error">
      {{ props.task.error_message ?? "分析失败，请检查视频质量后重试。" }}
    </p>

    <div class="task-actions">
      <button class="text-button" type="button" :disabled="!props.task || props.task.status !== 'failed'" @click="emit('retry')">
        <RefreshCw :size="15" aria-hidden="true" />
        重新分析
      </button>
      <button class="primary-button" type="button" :disabled="props.task?.status !== 'succeeded'" @click="emit('openReport')">
        <FileText :size="15" aria-hidden="true" />
        查看报告
      </button>
    </div>
  </section>
</template>
