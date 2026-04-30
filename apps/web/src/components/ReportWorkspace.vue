<script setup lang="ts">
import { computed, ref, watch } from "vue";
import MetricsChart from "./MetricsChart.vue";
import ScorePanel from "./ScorePanel.vue";
import SkeletonViewer from "./SkeletonViewer.vue";
import StageTimeline from "./StageTimeline.vue";
import type { AnalysisResult, AnalysisTask, ClassInfo, KeypointPayload, Phase, ScoreItem, Student } from "../types/api";

const props = defineProps<{
  result: AnalysisResult;
  keypoints: KeypointPayload;
  task?: AnalysisTask | null;
  classes: ClassInfo[];
  students: Student[];
  selectedClassId: string;
  selectedStudentId: string;
  videoPreviewUrl?: string;
}>();

const emit = defineEmits<{
  selectStudent: [studentId: string];
  print: [];
}>();

const activePhaseCode = ref(props.result.phases[0]?.code ?? "");
const activeMetricCode = ref(props.result.metrics[0]?.code ?? "");
const activeScoreItemCode = ref("");
const teacherRemark = ref("本次课堂建议安排落地缓冲专项练习，并在下一次测评中重点观察摆臂蹬伸同步性。");

const selectedClass = computed(() => props.classes.find((item) => item.id === props.selectedClassId));
const activePhase = computed(() => props.result.phases.find((phase) => phase.code === activePhaseCode.value) ?? props.result.phases[0]);
const activeFrame = computed(() => activePhase.value?.end_frame ?? props.keypoints.frames[0]?.frame ?? 0);
const playbackVideoUrl = computed(() => props.videoPreviewUrl || props.result.video.url || "");

const selectedStudent = computed(() =>
  props.students.find((student) => student.id === props.selectedStudentId) ?? props.students[0]
);

const relatedTasks = computed(() =>
  props.students.slice(0, 6).map((student, index) => ({
    id: `task-row-${student.id}`,
    student,
    status: index === 2 ? "待复核" : "已完成",
    score: student.latest_score
  }))
);

function selectPhase(phase: Phase): void {
  activePhaseCode.value = phase.code;
  const scoreItem = props.result.score_items.find((item) => item.related_phase_code === phase.code);
  if (scoreItem) {
    activeScoreItemCode.value = scoreItem.code;
    activeMetricCode.value = scoreItem.related_metric_code;
  }
}

function selectMetric(metricCode: string): void {
  activeMetricCode.value = metricCode;
  const scoreItem = props.result.score_items.find((item) => item.related_metric_code === metricCode);
  if (scoreItem) {
    activeScoreItemCode.value = scoreItem.code;
    activePhaseCode.value = scoreItem.related_phase_code;
  }
}

function selectScoreItem(item: ScoreItem): void {
  activeScoreItemCode.value = item.code;
  activeMetricCode.value = item.related_metric_code;
  activePhaseCode.value = item.related_phase_code;
}

watch(
  () => props.result.id,
  () => {
    activePhaseCode.value = props.result.phases[0]?.code ?? "";
    activeMetricCode.value = props.result.metrics[0]?.code ?? "";
    activeScoreItemCode.value = "";
  }
);
</script>

<template>
  <section class="report-page">
    <div class="report-context-bar">
      <div>
        <span>班级</span>
        <strong>{{ selectedClass?.name ?? "未选择班级" }}</strong>
      </div>
      <div>
        <span>学生</span>
        <strong>{{ props.result.session.student.student_no }} · {{ props.result.session.student.name }}</strong>
      </div>
      <div>
        <span>项目</span>
        <strong>{{ props.result.session.sport.name }}</strong>
      </div>
      <div>
        <span>分析状态</span>
        <strong>{{ props.task?.status === "succeeded" ? "已生成报告" : "示例报告" }}</strong>
      </div>
    </div>

    <div class="report-main-grid">
      <aside class="student-task-panel panel">
        <div class="panel-heading compact">
          <div>
            <h2>学生与任务</h2>
            <p>班级内最近评估</p>
          </div>
        </div>
        <button
          v-for="row in relatedTasks"
          :key="row.id"
          class="task-row"
          :class="{ active: row.student.id === selectedStudent?.id }"
          type="button"
          @click="emit('selectStudent', row.student.id)"
        >
          <span>
            <strong>{{ row.student.student_no }}</strong>
            {{ row.student.name }}
          </span>
          <em>{{ row.score }}</em>
          <small>{{ row.status }}</small>
        </button>
      </aside>

      <SkeletonViewer
        :keypoints="props.keypoints"
        :active-frame="activeFrame"
        :active-phase-name="activePhase?.name"
        :highlighted-metric-code="activeMetricCode"
        :video-preview-url="playbackVideoUrl"
      />

      <ScorePanel
        :result="props.result"
        :active-score-item-code="activeScoreItemCode"
        @select-score-item="selectScoreItem"
        @print="emit('print')"
      />
    </div>

    <StageTimeline
      :phases="props.result.phases"
      :active-phase-code="activePhaseCode"
      :key-frames="props.result.key_frames"
      @select-phase="selectPhase"
    />

    <div class="report-lower-grid">
      <MetricsChart :metrics="props.result.metrics" :active-metric-code="activeMetricCode" @metric-selected="selectMetric" />
      <section class="panel remark-panel">
        <div class="panel-heading compact">
          <div>
            <h2>教师备注</h2>
            <p>用于课堂复盘和报告导出</p>
          </div>
        </div>
        <textarea v-model="teacherRemark" rows="7" />
      </section>
    </div>
  </section>
</template>
