<script setup lang="ts">
import { Bell, Download, Printer, RefreshCw } from "lucide-vue-next";
import { computed } from "vue";

const props = defineProps<{
  title: string;
  subtitle: string;
  teacherName: string;
  busy?: boolean;
}>();

const emit = defineEmits<{
  refresh: [];
  print: [];
}>();

const today = computed(() =>
  new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    weekday: "short"
  }).format(new Date())
);
</script>

<template>
  <header class="topbar">
    <div class="topbar-title">
      <p>{{ today }}</p>
      <h1>{{ props.title }}</h1>
      <span>{{ props.subtitle }}</span>
    </div>

    <div class="topbar-actions">
      <button class="icon-button ghost" type="button" title="刷新数据" @click="emit('refresh')">
        <RefreshCw :size="17" :class="{ spin: props.busy }" aria-hidden="true" />
      </button>
      <button class="text-button" type="button" @click="emit('print')">
        <Printer :size="16" aria-hidden="true" />
        打印报告
      </button>
      <button class="text-button muted" type="button">
        <Download :size="16" aria-hidden="true" />
        导出数据
      </button>
      <button class="icon-button ghost" type="button" title="通知">
        <Bell :size="17" aria-hidden="true" />
      </button>
      <div class="teacher-chip">
        <span>教师</span>
        <strong>{{ props.teacherName }}</strong>
      </div>
    </div>
  </header>
</template>
