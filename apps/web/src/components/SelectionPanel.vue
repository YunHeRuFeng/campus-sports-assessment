<script setup lang="ts">
import { GraduationCap, ListChecks, Users } from "lucide-vue-next";
import type { ClassInfo, Sport, Student } from "../types/api";

const props = defineProps<{
  classes: ClassInfo[];
  students: Student[];
  sports: Sport[];
  selectedClassId: string;
  selectedStudentId: string;
  selectedSportCode: string;
}>();

const emit = defineEmits<{
  "update:selectedClassId": [value: string];
  "update:selectedStudentId": [value: string];
  "update:selectedSportCode": [value: string];
}>();

function readValue(event: Event): string {
  return (event.target as HTMLSelectElement).value;
}
</script>

<template>
  <section class="panel selection-panel">
    <div class="panel-heading">
      <div>
        <h2>班级与学生选择</h2>
        <p>按教学班、学生和体育项目创建评估任务</p>
      </div>
    </div>

    <div class="field-grid">
      <label class="field">
        <span><Users :size="15" aria-hidden="true" /> 班级</span>
        <select :value="props.selectedClassId" @change="emit('update:selectedClassId', readValue($event))">
          <option v-for="classInfo in props.classes" :key="classInfo.id" :value="classInfo.id">
            {{ classInfo.name }} · {{ classInfo.school_year }}
          </option>
        </select>
      </label>

      <label class="field">
        <span><GraduationCap :size="15" aria-hidden="true" /> 学生</span>
        <select :value="props.selectedStudentId" @change="emit('update:selectedStudentId', readValue($event))">
          <option v-for="student in props.students" :key="student.id" :value="student.id">
            {{ student.student_no }} · {{ student.name }} · 最近 {{ student.latest_score }} 分
          </option>
        </select>
      </label>

      <label class="field">
        <span><ListChecks :size="15" aria-hidden="true" /> 体育项目</span>
        <select :value="props.selectedSportCode" @change="emit('update:selectedSportCode', readValue($event))">
          <option v-for="sport in props.sports" :key="sport.code" :value="sport.code">
            {{ sport.name }}
          </option>
        </select>
      </label>
    </div>
  </section>
</template>
