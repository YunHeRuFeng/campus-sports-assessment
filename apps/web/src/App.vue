<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import AssessmentFlow from "./components/AssessmentFlow.vue";
import DashboardOverview from "./components/DashboardOverview.vue";
import ReportWorkspace from "./components/ReportWorkspace.vue";
import Sidebar from "./components/Sidebar.vue";
import Topbar from "./components/Topbar.vue";
import { apiClient, isMockMode } from "./services/apiClient";
import type {
  AnalysisResult,
  AnalysisTask,
  ClassInfo,
  KeypointPayload,
  Sport,
  Student,
  UploadVideoPayload
} from "./types/api";

type UploadSubmitPayload = UploadVideoPayload & { title: string };

const activeView = ref("workspace");
const loading = ref(false);
const uploading = ref(false);
const errorMessage = ref("");

const classes = ref<ClassInfo[]>([]);
const students = ref<Student[]>([]);
const sports = ref<Sport[]>([]);
const result = ref<AnalysisResult | null>(null);
const keypoints = ref<KeypointPayload | null>(null);
const task = ref<AnalysisTask | null>(null);

const selectedClassId = ref("");
const selectedStudentId = ref("");
const selectedSportCode = ref("standing_long_jump");
const teacherName = ref("体育教师");
const videoPreviewUrl = ref("");
let taskTimer: number | undefined;

const defaultClassName = "\u7acb\u5b9a\u8df3\u8fdc\u6837\u4f8b\u73ed";
const defaultClassGrade = "\u6d4b\u8bd5";
const defaultStudentName = "\u6837\u4f8b\u5b66\u751f";

const viewMeta: Record<string, { title: string; subtitle: string }> = {
  workspace: { title: "工作台首页", subtitle: "班级统计、待复核任务和最近评估记录" },
  assessment: { title: "动作评估", subtitle: "选择班级学生，上传单目视频并创建分析任务" },
  report: { title: "核心评估报告", subtitle: "中间 2D 视频骨架分析区、时间轴、曲线与教学建议" },
  classes: { title: "班级管理", subtitle: "班级列表、学生数量、最近评估时间和平均分" },
  students: { title: "学生档案", subtitle: "学生基础信息、历史成绩和常见动作问题" },
  rules: { title: "规则说明", subtitle: "多项目阶段识别、评分细则和教学建议口径" }
};

const currentTitle = computed(() => viewMeta[activeView.value]?.title ?? "教师后台");
const currentSubtitle = computed(() => viewMeta[activeView.value]?.subtitle ?? "校园体育动作规范评估系统");
const selectedClass = computed(() => classes.value.find((classInfo) => classInfo.id === selectedClassId.value) ?? null);

async function loadStudentsForClass(classId: string): Promise<void> {
  const list = await apiClient.getStudents(classId);
  students.value = list;
  if (!list.some((student) => student.id === selectedStudentId.value)) {
    selectedStudentId.value = list[0]?.id ?? "";
  }
}

async function loadLatestReportForStudent(studentId: string): Promise<void> {
  const history = await apiClient.getStudentHistory(studentId);
  const latestRecord = history.records[0];
  if (!latestRecord?.result_id) {
    result.value = null;
    keypoints.value = null;
    task.value = null;
    return;
  }

  const [reportData, keypointData] = await Promise.all([
    apiClient.getAnalysisResult(latestRecord.result_id),
    apiClient.getAnalysisResultKeypoints(latestRecord.result_id)
  ]);
  result.value = reportData;
  keypoints.value = keypointData;
  selectedSportCode.value = reportData.session.sport.code;
  selectedStudentId.value = reportData.session.student.id;
  task.value = {
    id: `history-${reportData.id}`,
    status: "succeeded",
    progress: 100,
    error_code: null,
    error_message: null,
    result_id: reportData.id
  };
}

async function loadInitialData(): Promise<void> {
  loading.value = true;
  errorMessage.value = "";
  try {
    const [classList, sportList] = await Promise.all([
      apiClient.getClasses(),
      apiClient.getSports()
    ]);

    classes.value = classList.length
      ? classList
      : isMockMode
        ? classList
        : [
            await apiClient.createClass({
              name: defaultClassName,
              grade: defaultClassGrade,
              school_year: "2025-2026"
            })
          ];
    sports.value = sportList;
    selectedClassId.value = selectedClassId.value || classes.value[0]?.id || "";
    selectedSportCode.value = sportList[0]?.code ?? "standing_long_jump";

    if (selectedClassId.value) {
      await loadStudentsForClass(selectedClassId.value);
    }

    if (!isMockMode && selectedClassId.value && !students.value.length) {
      const student = await apiClient.createStudent(selectedClassId.value, {
        student_no: "DEMO-001",
        name: defaultStudentName,
        gender: "unknown",
        height_cm: 170,
        weight_kg: 60
      });
      students.value = [student];
      selectedStudentId.value = student.id;
    }

    if (isMockMode) {
      const [reportData, keypointData] = await Promise.all([
        apiClient.getAnalysisResult("result-standing-long-jump-demo"),
        apiClient.getAnalysisResultKeypoints("result-standing-long-jump-demo")
      ]);
      result.value = reportData;
      keypoints.value = keypointData;
      selectedSportCode.value = reportData.session.sport.code;
      selectedStudentId.value =
        students.value.find((student) => student.id === reportData.session.student.id)?.id ?? students.value[0]?.id ?? "";
      task.value = {
        id: "task-standing-long-jump-demo",
        status: "succeeded",
        progress: 100,
        error_code: null,
        error_message: null,
        result_id: reportData.id
      };
    } else {
      selectedStudentId.value = selectedStudentId.value || students.value[0]?.id || "";
      if (selectedStudentId.value) {
        await loadLatestReportForStudent(selectedStudentId.value);
      } else {
        result.value = null;
        keypoints.value = null;
        task.value = null;
      }
    }
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "前端数据加载失败";
  } finally {
    loading.value = false;
  }
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function simulateTaskProgress(initialTask: AnalysisTask): void {
  window.clearInterval(taskTimer);
  const checkpoints = [42, 68, 86, 100];
  let index = 0;
  task.value = initialTask;
  taskTimer = window.setInterval(() => {
    const progress = checkpoints[index] ?? 100;
    task.value = {
      ...initialTask,
      status: progress >= 100 ? "succeeded" : "processing",
      progress,
      result_id: progress >= 100 ? result.value?.id ?? "result-standing-long-jump-demo" : null
    };
    index += 1;
    if (progress >= 100) {
      window.clearInterval(taskTimer);
      activeView.value = "report";
    }
  }, 700);
}

function clearVideoPreviewUrl(): void {
  if (videoPreviewUrl.value.startsWith("blob:")) {
    URL.revokeObjectURL(videoPreviewUrl.value);
  }
  videoPreviewUrl.value = "";
}

async function pollAnalysisTask(taskId: string): Promise<void> {
  window.clearInterval(taskTimer);
  for (let attempt = 0; attempt < 120; attempt += 1) {
    const nextTask = await apiClient.getAnalysisTask(taskId);
    task.value = nextTask;

    if (nextTask.status === "failed") {
      throw new Error(nextTask.error_message ?? "分析任务失败，请检查视频质量后重试。");
    }

    if (nextTask.status === "succeeded" && nextTask.result_id) {
      const [reportData, keypointData] = await Promise.all([
        apiClient.getAnalysisResult(nextTask.result_id),
        apiClient.getAnalysisResultKeypoints(nextTask.result_id)
      ]);
      result.value = reportData;
      keypoints.value = keypointData;
      selectedSportCode.value = reportData.session.sport.code;
      selectedStudentId.value = reportData.session.student.id;
      activeView.value = "report";
      return;
    }

    await delay(1500);
  }
  throw new Error("分析任务超时，请稍后在任务列表中重新打开报告。");
}

async function handleUpload(payload: UploadSubmitPayload): Promise<void> {
  if (!selectedStudentId.value) {
    errorMessage.value = "请先选择学生";
    return;
  }

  uploading.value = true;
  errorMessage.value = "";
  try {
    const session = await apiClient.createAssessmentSession({
      student_id: selectedStudentId.value,
      sport_code: selectedSportCode.value,
      title: payload.title
    });

    const uploadResponse = await apiClient.uploadSessionVideo(session.id, payload);
    clearVideoPreviewUrl();
    videoPreviewUrl.value = isMockMode
      ? ""
      : uploadResponse.video.url ?? URL.createObjectURL(payload.file);
    task.value = uploadResponse.task;

    if (isMockMode) {
      simulateTaskProgress(uploadResponse.task);
    } else {
      void pollAnalysisTask(uploadResponse.task.id).catch((error) => {
        errorMessage.value = error instanceof Error ? error.message : "分析任务轮询失败";
      });
    }
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "创建分析任务失败";
  } finally {
    uploading.value = false;
  }
}

async function retryTask(): Promise<void> {
  if (!task.value) {
    return;
  }
  const nextTask = await apiClient.retryAnalysisTask(task.value.id);
  task.value = nextTask;
  if (isMockMode) {
    simulateTaskProgress(nextTask);
  } else {
    void pollAnalysisTask(nextTask.id).catch((error) => {
      errorMessage.value = error instanceof Error ? error.message : "分析任务轮询失败";
    });
  }
}

function printReport(): void {
  window.print();
}

watch(selectedClassId, async (classId, previousClassId) => {
  if (classId && classId !== previousClassId) {
    await loadStudentsForClass(classId);
  }
});

onMounted(loadInitialData);

onBeforeUnmount(() => {
  window.clearInterval(taskTimer);
  clearVideoPreviewUrl();
});
</script>

<template>
  <div class="app-shell">
    <Sidebar :active-view="activeView" @update:active-view="activeView = $event" />

    <div class="main-shell">
      <Topbar
        :title="currentTitle"
        :subtitle="currentSubtitle"
        :teacher-name="teacherName"
        :busy="loading"
        @refresh="loadInitialData"
        @print="printReport"
      />

      <main class="content-area">
        <div v-if="errorMessage" class="error-banner">{{ errorMessage }}</div>

        <DashboardOverview
          v-if="activeView === 'workspace'"
          :classes="classes"
          :students="students"
          :selected-class="selectedClass"
          :result="result"
        />

        <AssessmentFlow
          v-else-if="activeView === 'assessment'"
          :classes="classes"
          :students="students"
          :sports="sports"
          :selected-class-id="selectedClassId"
          :selected-student-id="selectedStudentId"
          :selected-sport-code="selectedSportCode"
          :task="task"
          :uploading="uploading"
          @update:selected-class-id="selectedClassId = $event"
          @update:selected-student-id="selectedStudentId = $event"
          @update:selected-sport-code="selectedSportCode = $event"
          @upload="handleUpload"
          @retry="retryTask"
          @open-report="activeView = 'report'"
        />

        <ReportWorkspace
          v-else-if="activeView === 'report' && result && keypoints"
          :result="result"
          :keypoints="keypoints"
          :task="task"
          :classes="classes"
          :students="students"
          :selected-class-id="selectedClassId"
          :selected-student-id="selectedStudentId"
          :video-preview-url="videoPreviewUrl"
          @select-student="selectedStudentId = $event"
          @print="printReport"
        />

        <section v-else-if="activeView === 'classes'" class="directory-page">
          <section class="panel">
            <div class="panel-heading">
              <div>
                <h2>班级列表</h2>
                <p>学生数量、学年和最近一次评估概览</p>
              </div>
            </div>
            <div class="data-table">
              <div class="table-row table-head">
                <span>班级</span>
                <span>年级</span>
                <span>学年</span>
                <span>学生数</span>
                <span>最近评估</span>
                <span>平均分</span>
              </div>
              <button
                v-for="classInfo in classes"
                :key="classInfo.id"
                class="table-row table-button"
                type="button"
                @click="selectedClassId = classInfo.id; activeView = 'assessment'"
              >
                <strong>{{ classInfo.name }}</strong>
                <span>{{ classInfo.grade }}</span>
                <span>{{ classInfo.school_year }}</span>
                <span>{{ classInfo.student_count }}</span>
                <span>今日</span>
                <span>{{ classInfo.id === selectedClassId ? "76.8" : "78.4" }}</span>
              </button>
            </div>
          </section>
        </section>

        <section v-else-if="activeView === 'students'" class="directory-page">
          <section class="panel">
            <div class="panel-heading">
              <div>
                <h2>学生档案</h2>
                <p>基础信息、最近成绩和常见问题</p>
              </div>
            </div>
            <div class="student-card-grid">
              <button
                v-for="student in students"
                :key="student.id"
                class="student-card"
                :class="{ active: student.id === selectedStudentId }"
                type="button"
                @click="selectedStudentId = student.id; activeView = 'report'"
              >
                <span>{{ student.student_no }}</span>
                <strong>{{ student.name }}</strong>
                <em>{{ student.latest_score }} 分 · {{ student.latest_grade }}</em>
                <small>身高 {{ student.height_cm }}cm · 体重 {{ student.weight_kg }}kg</small>
              </button>
            </div>
          </section>
        </section>

        <section v-else-if="activeView === 'rules'" class="directory-page rules-page">
          <section class="panel">
            <div class="panel-heading">
              <div>
                <h2>多项目评分规则</h2>
                <p>围绕动作阶段、关键指标和教师可解释反馈组织</p>
              </div>
            </div>
            <div class="rules-grid">
              <article>
                <strong>立定跳远</strong>
                <span>起跳准备、摆臂蹬伸、腾空、落地缓冲、稳定结束</span>
              </article>
              <article>
                <strong>仰卧起坐</strong>
                <span>完成次数、卷腹幅度、还原质量、膝部稳定、动作节奏</span>
              </article>
              <article>
                <strong>深蹲/半蹲</strong>
                <span>下蹲深度、躯干稳定、膝踝轨迹、复位稳定、动作节奏</span>
              </article>
              <article>
                <strong>教学反馈</strong>
                <span>针对不同项目高频问题给出课堂纠错提示，支持教师备注</span>
              </article>
            </div>
          </section>
        </section>

        <section v-else class="empty-state panel">
          <strong>数据加载中</strong>
          <span>正在读取班级、学生、报告和关键点 mock 数据</span>
        </section>
      </main>
    </div>
  </div>
</template>
