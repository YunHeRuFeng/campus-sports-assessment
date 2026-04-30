<script setup lang="ts">
import { AlertTriangle, CheckCircle2, Edit3, Printer } from "lucide-vue-next";
import type { AnalysisResult, ScoreItem } from "../types/api";

const props = defineProps<{
  result: AnalysisResult;
  activeScoreItemCode?: string;
}>();

const emit = defineEmits<{
  selectScoreItem: [item: ScoreItem];
  print: [];
}>();
</script>

<template>
  <aside class="score-panel">
    <section class="score-summary">
      <div>
        <span>总分</span>
        <strong>{{ props.result.score.total }}</strong>
        <em>等级 {{ props.result.score.grade }}</em>
      </div>
      <p>{{ props.result.score.summary }}</p>
      <button class="text-button" type="button" @click="emit('print')">
        <Printer :size="15" aria-hidden="true" />
        生成报告
      </button>
    </section>

    <section class="score-section">
      <div class="section-title">
        <h3>评分细则</h3>
        <span>{{ props.result.score_items.length }} 项</span>
      </div>
      <button
        v-for="item in props.result.score_items"
        :key="item.code"
        class="score-item"
        :class="[item.level, { active: props.activeScoreItemCode === item.code }]"
        type="button"
        @click="emit('selectScoreItem', item)"
      >
        <div>
          <strong>{{ item.name }}</strong>
          <span>{{ item.reason }}</span>
        </div>
        <em>{{ item.score }}/{{ item.max_score }}</em>
      </button>
    </section>

    <section class="score-section">
      <div class="section-title">
        <h3>教学建议</h3>
        <span>可教师复核</span>
      </div>
      <article v-for="feedback in props.result.feedback" :key="feedback.id" class="feedback-card" :class="feedback.severity">
        <div>
          <AlertTriangle v-if="feedback.severity === 'risk'" :size="16" aria-hidden="true" />
          <CheckCircle2 v-else :size="16" aria-hidden="true" />
          <strong>{{ feedback.title }}</strong>
        </div>
        <p>{{ feedback.body }}</p>
        <span v-if="feedback.teacher_edited"><Edit3 :size="13" aria-hidden="true" /> 教师已编辑</span>
      </article>
    </section>
  </aside>
</template>
