export type Gender = "male" | "female" | "unknown";
export type TaskStatus = "pending" | "processing" | "succeeded" | "failed";
export type AssessmentSessionStatus = "draft" | "uploaded" | "analyzing" | "completed" | "failed";
export type CameraView = "side" | "front_side" | "unknown";
export type MetricLevel = "ok" | "warning" | "risk";
export type FeedbackSeverity = "info" | "warning" | "risk";

export interface ApiErrorPayload {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
}

export interface TeacherUser {
  id: string;
  display_name: string;
  role: "teacher";
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  user: TeacherUser;
}

export interface ClassInfo {
  id: string;
  name: string;
  grade: string;
  school_year: string;
  student_count: number;
}

export interface Student {
  id: string;
  student_no: string;
  name: string;
  gender: Gender;
  height_cm: number;
  weight_kg: number;
  latest_score: number;
  latest_grade: string;
}

export interface StudentHistory {
  student: Pick<Student, "id" | "student_no" | "name">;
  records: Array<{
    result_id: string;
    session_id: string;
    sport_name: string;
    created_at: string;
    total_score: number;
    grade: string;
    summary: string;
  }>;
}

export interface Sport {
  id: string;
  code: string;
  name: string;
  is_active: boolean;
}

export interface AssessmentSession {
  id: string;
  student_id: string;
  sport_code: string;
  status: AssessmentSessionStatus;
}

export interface CreateAssessmentSessionPayload {
  student_id: string;
  sport_code: string;
  title: string;
}

export interface VideoInfo {
  id: string;
  original_filename?: string;
  url?: string;
  annotated_url?: string;
  duration_ms: number;
  width: number;
  height: number;
  fps: number;
  frame_count?: number;
}

export interface AnalysisTask {
  id: string;
  status: TaskStatus;
  progress: number;
  error_code?: string | null;
  error_message?: string | null;
  result_id?: string | null;
}

export interface UploadVideoResponse {
  video: VideoInfo;
  task: AnalysisTask;
}

export interface UploadVideoPayload {
  file: File;
  camera_view: CameraView;
  notes?: string;
}

export interface AnalysisResult {
  id: string;
  session: {
    id: string;
    student: Pick<Student, "id" | "student_no" | "name">;
    sport: Pick<Sport, "code" | "name">;
  };
  video: Required<Pick<VideoInfo, "id" | "url" | "annotated_url" | "duration_ms" | "fps" | "width" | "height">>;
  score: {
    total: number;
    grade: string;
    summary: string;
  };
  key_frames: Record<string, number>;
  phases: Phase[];
  metrics: Metric[];
  score_items: ScoreItem[];
  feedback: FeedbackItem[];
}

export interface Phase {
  code: string;
  name: string;
  start_frame: number;
  end_frame: number;
  start_time_ms: number;
  end_time_ms: number;
  confidence: number;
}

export interface MetricPoint {
  frame: number;
  time_ms: number;
  value: number;
}

export interface Metric {
  code: string;
  name: string;
  value: number;
  unit: string;
  level: MetricLevel;
  description: string;
  series: MetricPoint[];
}

export interface ScoreItem {
  code: string;
  name: string;
  score: number;
  max_score: number;
  level: MetricLevel;
  reason: string;
  related_metric_code: string;
  related_phase_code: string;
}

export interface FeedbackItem {
  id: string;
  severity: FeedbackSeverity;
  title: string;
  body: string;
  related_metric_code: string;
  related_phase_code: string;
  teacher_edited: boolean;
}

export interface Landmark {
  name: string;
  x: number;
  y: number;
  z: number;
  visibility: number;
  pixel?: {
    x: number;
    y: number;
  };
}

export interface KeypointFrame {
  frame: number;
  time_ms: number;
  pose_detected: boolean;
  landmarks: Landmark[];
}

export interface KeypointPayload {
  fps: number;
  width: number;
  height: number;
  landmark_schema: string;
  frames: KeypointFrame[];
}

export interface ClassStats {
  class_id: string;
  sport_code: string;
  student_count: number;
  assessed_count: number;
  average_score: number;
  grade_distribution: Record<string, number>;
  common_issues: Array<{
    code: string;
    name: string;
    count: number;
  }>;
}
