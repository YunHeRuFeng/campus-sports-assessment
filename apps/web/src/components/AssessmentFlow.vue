<script setup lang="ts">
import SelectionPanel from "./SelectionPanel.vue";
import TaskStatusCard from "./TaskStatusCard.vue";
import UploadCard from "./UploadCard.vue";
import type { AnalysisTask, ClassInfo, Sport, Student, UploadVideoPayload } from "../types/api";

defineProps<{
  classes: ClassInfo[];
  students: Student[];
  sports: Sport[];
  selectedClassId: string;
  selectedStudentId: string;
  selectedSportCode: string;
  task?: AnalysisTask | null;
  uploading?: boolean;
}>();

const emit = defineEmits<{
  "update:selectedClassId": [value: string];
  "update:selectedStudentId": [value: string];
  "update:selectedSportCode": [value: string];
  upload: [payload: UploadVideoPayload & { title: string }];
  retry: [];
  openReport: [];
}>();
</script>

<template>
  <section class="assessment-page">
    <div class="assessment-grid">
      <SelectionPanel
        :classes="classes"
        :students="students"
        :sports="sports"
        :selected-class-id="selectedClassId"
        :selected-student-id="selectedStudentId"
        :selected-sport-code="selectedSportCode"
        @update:selected-class-id="emit('update:selectedClassId', $event)"
        @update:selected-student-id="emit('update:selectedStudentId', $event)"
        @update:selected-sport-code="emit('update:selectedSportCode', $event)"
      />

      <UploadCard :disabled="!selectedClassId || !selectedStudentId" :uploading="uploading" @submit="emit('upload', $event)" />
    </div>

    <TaskStatusCard :task="task" @retry="emit('retry')" @open-report="emit('openReport')" />
  </section>
</template>
