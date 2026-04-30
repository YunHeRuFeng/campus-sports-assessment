<script setup lang="ts">
import { AlertTriangle, ClipboardList, Clock3, TrendingUp, Users } from "lucide-vue-next";
import { computed } from "vue";
import type { AnalysisResult, ClassInfo, Student } from "../types/api";

const props = defineProps<{
  classes: ClassInfo[];
  students: Student[];
  selectedClass?: ClassInfo | null;
  result?: AnalysisResult | null;
}>();

const assessedStudents = computed(() => props.students.filter((student) => student.latest_score > 0));
const averageScore = computed(() => {
  if (!assessedStudents.value.length) {
    return 0;
  }
  const total = assessedStudents.value.reduce((sum, student) => sum + student.latest_score, 0);
  return Math.round((total / assessedStudents.value.length) * 10) / 10;
});

const gradeDistribution = computed(() => {
  return assessedStudents.value.reduce<Record<string, number>>((distribution, student) => {
    distribution[student.latest_grade] = (distribution[student.latest_grade] ?? 0) + 1;
    return distribution;
  }, {});
});

const highFrequencyIssues = computed(() =>
  props.result?.feedback.map((item, index) => ({
    ...item,
    count: [15, 10, 7][index] ?? 5
  })) ?? []
);

const recentRecords = computed(() =>
  props.students.slice(0, 5).map((student, index) => ({
    id: student.id,
    student_no: student.student_no,
    name: student.name,
    sport_name: "立定跳远",
    created_at: ["今日 10:20", "今日 09:45", "昨日 16:30", "昨日 15:10", "周二 11:05"][index] ?? "本周",
    total_score: student.latest_score,
    grade: student.latest_grade,
    summary: index === 0 ? "落地缓冲不足，摆臂时序偏晚" : "动作完成度稳定，建议继续巩固"
  }))
);
</script>

<template>
  <section class="workspace-page">
    <div class="stat-grid">
      <article class="stat-card">
        <div class="stat-icon green"><ClipboardList :size="20" aria-hidden="true" /></div>
        <span>今日上传视频</span>
        <strong>12</strong>
        <small>含 3 个待复核报告</small>
      </article>
      <article class="stat-card">
        <div class="stat-icon blue"><Users :size="20" aria-hidden="true" /></div>
        <span>当前班级</span>
        <strong>{{ props.selectedClass?.name ?? "未选择" }}</strong>
        <small>{{ props.selectedClass?.student_count ?? 0 }} 名学生</small>
      </article>
      <article class="stat-card">
        <div class="stat-icon amber"><TrendingUp :size="20" aria-hidden="true" /></div>
        <span>班级平均分</span>
        <strong>{{ averageScore || "--" }}</strong>
        <small>已评估 {{ assessedStudents.length }} 人</small>
      </article>
      <article class="stat-card">
        <div class="stat-icon red"><Clock3 :size="20" aria-hidden="true" /></div>
        <span>待复核任务</span>
        <strong>3</strong>
        <small>2 个风险项需教师确认</small>
      </article>
    </div>

    <div class="overview-layout">
      <section class="panel">
        <div class="panel-heading">
          <div>
            <h2>班级统计概览</h2>
            <p>按立定跳远最近一次评估汇总</p>
          </div>
        </div>
        <div class="grade-bars">
          <div v-for="grade in ['A', 'B', 'C', 'D']" :key="grade" class="grade-row">
            <span>{{ grade }}</span>
            <div class="bar-track">
              <div
                class="bar-fill"
                :style="{ width: `${Math.min(((gradeDistribution[grade] ?? 0) / Math.max(assessedStudents.length, 1)) * 100, 100)}%` }"
              />
            </div>
            <strong>{{ gradeDistribution[grade] ?? 0 }}</strong>
          </div>
        </div>
      </section>

      <section class="panel">
        <div class="panel-heading">
          <div>
            <h2>高频动作问题</h2>
            <p>用于快速安排分层教学</p>
          </div>
        </div>
        <div class="issue-list">
          <div v-for="issue in highFrequencyIssues" :key="issue.id" class="issue-row" :class="issue.severity">
            <AlertTriangle :size="17" aria-hidden="true" />
            <div>
              <strong>{{ issue.title }}</strong>
              <span>{{ issue.body }}</span>
            </div>
            <em>{{ issue.count }} 人</em>
          </div>
        </div>
      </section>
    </div>

    <section class="panel">
      <div class="panel-heading">
        <div>
          <h2>最近评估记录</h2>
          <p>学生、项目、成绩和关键问题</p>
        </div>
      </div>
      <div class="data-table">
        <div class="table-row table-head">
          <span>学号</span>
          <span>姓名</span>
          <span>项目</span>
          <span>时间</span>
          <span>分数</span>
          <span>摘要</span>
        </div>
        <div v-for="record in recentRecords" :key="record.id" class="table-row">
          <span>{{ record.student_no }}</span>
          <strong>{{ record.name }}</strong>
          <span>{{ record.sport_name }}</span>
          <span>{{ record.created_at }}</span>
          <span class="score-pill">{{ record.total_score }} / {{ record.grade }}</span>
          <span>{{ record.summary }}</span>
        </div>
      </div>
    </section>
  </section>
</template>
