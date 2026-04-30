import type {
  AnalysisResult,
  AnalysisTask,
  AssessmentSession,
  ClassInfo,
  CreateAssessmentSessionPayload,
  KeypointPayload,
  LoginResponse,
  Sport,
  Student,
  StudentHistory,
  UploadVideoPayload,
  UploadVideoResponse
} from "../types/api";

const DEFAULT_API_BASE_URL = "/api/v1";
const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim();
const API_BASE_URL = normalizeApiBaseUrl(configuredApiBaseUrl);
const USE_MOCK = import.meta.env.VITE_USE_MOCK === "true";

export const isMockMode = USE_MOCK;

const FALLBACK_CLASS_NAME = "\u7acb\u5b9a\u8df3\u8fdc\u6837\u4f8b\u73ed";
const FALLBACK_CLASS_GRADE = "\u6d4b\u8bd5";
const FALLBACK_STUDENT_NAME = "\u6837\u4f8b\u5b66\u751f";
const FALLBACK_SCORE_SUMMARY = "\u52a8\u4f5c\u8f83\u597d\uff0c\u6709\u5c40\u90e8\u6280\u672f\u7ec6\u8282\u53ef\u4ee5\u4f18\u5316\u3002";

interface StudentBucket {
  class_id: string;
  students: Student[];
}

function normalizeApiBaseUrl(value?: string): string {
  if (!value || value === "http://localhost:8080") {
    return DEFAULT_API_BASE_URL;
  }
  const trimmed = value.replace(/\/+$/, "");
  if (trimmed.startsWith("/")) {
    if (trimmed.endsWith("/api")) {
      return `${trimmed}/v1`;
    }
    return trimmed.endsWith("/api/v1") ? trimmed : `${trimmed}/api/v1`;
  }
  return trimmed.endsWith("/api/v1") ? trimmed : `${trimmed}/api/v1`;
}

function resolveApiMediaUrl(value: string | null | undefined): string | undefined {
  if (!value) {
    return undefined;
  }
  if (/^https?:\/\//i.test(value) || value.startsWith("blob:")) {
    return value;
  }
  if (API_BASE_URL.startsWith("http") && value.startsWith("/")) {
    return `${new URL(API_BASE_URL).origin}${value}`;
  }
  return value;
}

function normalizeVideoInfo<T extends { url?: string | null; annotated_url?: string | null }>(video: T): T {
  return {
    ...video,
    url: resolveApiMediaUrl(video.url),
    annotated_url: resolveApiMediaUrl(video.annotated_url)
  } as T;
}

const sports: Sport[] = [
  {
    id: "sport-standing-long-jump",
    code: "standing_long_jump",
    name: "立定跳远",
    is_active: true
  },
  {
    id: "sport-sit-up",
    code: "sit_up",
    name: "1 分钟仰卧起坐",
    is_active: true
  },
  {
    id: "sport-squat",
    code: "squat",
    name: "深蹲/半蹲训练",
    is_active: true
  }
];

async function requestJson<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers ?? {})
    },
    ...options
  });

  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const message = payload?.error?.message ?? `接口请求失败：${response.status}`;
    throw new Error(message);
  }

  return response.json() as Promise<T>;
}

async function readMock<T>(filename: string): Promise<T> {
  const response = await fetch(`/mock/${filename}`);
  if (!response.ok) {
    throw new Error(`无法读取 mock/${filename}`);
  }
  return response.json() as Promise<T>;
}

function isQuestionMarkPlaceholder(value: string | null | undefined): boolean {
  const trimmed = value?.trim() ?? "";
  return trimmed.length > 0 && /^\?+$/.test(trimmed);
}

function textOrFallback(value: string | null | undefined, fallback: string): string {
  const trimmed = value?.trim() ?? "";
  return trimmed && !isQuestionMarkPlaceholder(trimmed) ? trimmed : fallback;
}

function normalizeClassInfo(classInfo: ClassInfo): ClassInfo {
  return {
    ...classInfo,
    name: textOrFallback(classInfo.name, FALLBACK_CLASS_NAME),
    grade: textOrFallback(classInfo.grade, FALLBACK_CLASS_GRADE),
    school_year: textOrFallback(classInfo.school_year, "2025-2026")
  };
}

function normalizeStudent(student: Student): Student {
  return {
    ...student,
    student_no: textOrFallback(student.student_no, "DEMO-001"),
    name: textOrFallback(student.name, FALLBACK_STUDENT_NAME),
    gender: student.gender ?? "unknown",
    height_cm: student.height_cm ?? 0,
    weight_kg: student.weight_kg ?? 0,
    latest_score: student.latest_score ?? 0,
    latest_grade: student.latest_grade ?? "-"
  };
}

function normalizeAnalysisResult(result: AnalysisResult): AnalysisResult {
  return {
    ...result,
    video: normalizeVideoInfo(result.video),
    session: {
      ...result.session,
      student: {
        ...result.session.student,
        student_no: textOrFallback(result.session.student.student_no, "DEMO-001"),
        name: textOrFallback(result.session.student.name, FALLBACK_STUDENT_NAME)
      }
    },
    score: {
      ...result.score,
      summary: textOrFallback(result.score.summary, FALLBACK_SCORE_SUMMARY)
    }
  };
}

export const apiClient = {
  async login(username: string, password: string): Promise<LoginResponse> {
    if (USE_MOCK) {
      return {
        access_token: "mock-teacher-token",
        token_type: "bearer",
        user: {
          id: "teacher-001",
          display_name: username || "体育教师",
          role: "teacher"
        }
      };
    }

    return requestJson<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password })
    });
  },

  async getClasses(): Promise<ClassInfo[]> {
    if (USE_MOCK) {
      const classes = await readMock<ClassInfo[]>("classes.json");
      return classes.map(normalizeClassInfo);
    }
    const classes = await requestJson<ClassInfo[]>("/classes");
    return classes.map(normalizeClassInfo);
  },

  async getStudents(classId: string): Promise<Student[]> {
    if (USE_MOCK) {
      const buckets = await readMock<StudentBucket[]>("students.json");
      return (buckets.find((bucket) => bucket.class_id === classId)?.students ?? []).map(normalizeStudent);
    }
    const students = await requestJson<Student[]>(`/classes/${classId}/students`);
    return students.map(normalizeStudent);
  },

  async createClass(payload: { name: string; grade?: string; school_year?: string }): Promise<ClassInfo> {
    const classInfo = await requestJson<ClassInfo>("/classes", {
      method: "POST",
      body: JSON.stringify(payload)
    });
    return normalizeClassInfo(classInfo);
  },

  async createStudent(
    classId: string,
    payload: { student_no?: string; name: string; gender?: string; height_cm?: number; weight_kg?: number }
  ): Promise<Student> {
    const student = await requestJson<Student>(`/classes/${classId}/students`, {
      method: "POST",
      body: JSON.stringify(payload)
    });
    return normalizeStudent(student);
  },

  async getStudentHistory(studentId: string): Promise<StudentHistory> {
    if (USE_MOCK) {
      const result = await readMock<AnalysisResult>("analysis-result-standing-long-jump.json");
      return {
        student: result.session.student,
        records: [
          {
            result_id: result.id,
            session_id: result.session.id,
            sport_name: result.session.sport.name,
            created_at: "2026-04-30T10:00:00Z",
            total_score: result.score.total,
            grade: result.score.grade,
            summary: result.score.summary
          }
        ]
      };
    }
    return requestJson<StudentHistory>(`/students/${studentId}/history`);
  },

  async getSports(): Promise<Sport[]> {
    if (USE_MOCK) {
      return sports;
    }
    return requestJson<Sport[]>("/sports");
  },

  async createAssessmentSession(payload: CreateAssessmentSessionPayload): Promise<AssessmentSession> {
    if (USE_MOCK) {
      return {
        id: "session-standing-long-jump-demo",
        student_id: payload.student_id,
        sport_code: payload.sport_code,
        status: "draft"
      };
    }

    return requestJson<AssessmentSession>("/assessment-sessions", {
      method: "POST",
      body: JSON.stringify(payload)
    });
  },

  async uploadSessionVideo(sessionId: string, payload: UploadVideoPayload): Promise<UploadVideoResponse> {
    if (USE_MOCK) {
      const response = await readMock<UploadVideoResponse>("task-processing.json");
      return {
        video: {
          ...response.video,
          id: `video-${sessionId}`,
          original_filename: payload.file.name
        },
        task: {
          ...response.task,
          id: `task-${sessionId}`,
          status: "processing",
          progress: 28
        }
      };
    }

    const form = new FormData();
    form.append("file", payload.file);
    form.append("camera_view", payload.camera_view);
    if (payload.notes) {
      form.append("notes", payload.notes);
    }

    const response = await fetch(`${API_BASE_URL}/assessment-sessions/${sessionId}/videos`, {
      method: "POST",
      body: form
    });

    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new Error(body?.error?.message ?? "视频上传失败");
    }

    const uploadResponse = await response.json() as UploadVideoResponse;
    return {
      ...uploadResponse,
      video: normalizeVideoInfo(uploadResponse.video)
    };
  },

  async getAnalysisTask(taskId: string): Promise<AnalysisTask> {
    if (USE_MOCK) {
      const response = await readMock<UploadVideoResponse>("task-processing.json");
      return {
        ...response.task,
        id: taskId,
        status: "processing",
        progress: 66,
        result_id: null
      };
    }
    return requestJson<AnalysisTask>(`/analysis-tasks/${taskId}`);
  },

  async retryAnalysisTask(taskId: string): Promise<AnalysisTask> {
    if (USE_MOCK) {
      return {
        id: `${taskId}-retry`,
        status: "pending",
        progress: 0,
        error_code: null,
        error_message: null,
        result_id: null
      };
    }
    return requestJson<AnalysisTask>(`/analysis-tasks/${taskId}/retry`, { method: "POST" });
  },

  async getAnalysisResult(resultId: string): Promise<AnalysisResult> {
    if (USE_MOCK) {
      const result = await readMock<AnalysisResult>("analysis-result-standing-long-jump.json");
      return normalizeAnalysisResult({ ...result, id: resultId || result.id });
    }
    const result = await requestJson<AnalysisResult>(`/analysis-results/${resultId}`);
    return normalizeAnalysisResult(result);
  },

  async getAnalysisResultKeypoints(resultId: string): Promise<KeypointPayload> {
    if (USE_MOCK) {
      void resultId;
      return readMock<KeypointPayload>("keypoints-sample.json");
    }
    return requestJson<KeypointPayload>(`/analysis-results/${resultId}/keypoints`);
  }
};
