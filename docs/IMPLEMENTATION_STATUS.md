# 实现状态与集成记录

日期：2026-04-30

## 当前目标

并发实现校园体育动作规范评估与教学辅助系统 MVP：

- 前端：教师后台，2D 视频骨架分析区。
- 后端：FastAPI + SQLite，支持班级、学生、视频、任务、报告。
- 算法：MediaPipe 0.10.35 Pose，首期立定跳远分析，结构支持多动作扩展。

## 全局约束

- 中间展示区必须是 2D。
- 立定跳远是 MVP，最终系统要支持多个校园体育动作。
- 不做跑步风险评估 App。
- 不做 3D mesh 主界面。
- 评分和建议必须可解释。

## 并发任务

| 模块 | 负责人 | 写入范围 | 状态 |
|---|---|---|---|
| 后端 API/数据库 | worker | `apps/api` 除 `algorithms`/`workers` | 已完成 |
| MediaPipe 算法 | worker | `apps/api/app/algorithms`, `apps/api/app/workers` | 已完成 |
| 前端教师后台 | worker | `apps/web` | 已完成 |
| 总控集成 | parent | 根目录、`docs`、启动说明 | 已完成首轮 |

## 集成待检查

- [x] 后端能启动
- [x] 前端能启动
- [x] `/api/v1/health` 可访问
- [x] `/api/v1/sports` 返回 `standing_long_jump`
- [x] 视频上传能创建任务
- [x] 算法能输出关键点/阶段/指标/评分
- [x] 前端报告页能使用 mock 展示
- [x] 前端能切换真实 API
- [x] 文档启动命令完整

## 验证记录

- `apps/api`: `.venv\Scripts\python.exe -m pytest -q` -> 7 passed。
- `apps/api`: FastAPI、SQLAlchemy、MediaPipe、OpenCV 导入成功。
- `apps/api`: 45 帧样例视频真实 MediaPipe 冒烟测试成功，输出 5 个阶段、18 个指标、3 条反馈。
- `apps/web`: `npm run build` 通过。
- 服务地址：
  - 后端：`http://127.0.0.1:8000/api/v1/health`
  - 前端：`http://127.0.0.1:5174`

## API 冒烟测试记录

2026-04-30 已完成一轮接口功能测试：25 项通过，0 项失败。

覆盖范围：

- `GET /api/v1/health`
- `GET /api/v1/sports`
- `POST /api/v1/classes`
- `GET /api/v1/classes`
- `GET /api/v1/classes/{id}`
- `PATCH /api/v1/classes/{id}`
- `DELETE /api/v1/classes/{id}`
- `POST /api/v1/classes/{id}/students`
- `GET /api/v1/classes/{id}/students`
- `GET /api/v1/students/{id}`
- `PATCH /api/v1/students/{id}`
- `DELETE /api/v1/students/{id}`
- `GET /api/v1/students/{id}/history`
- `POST /api/v1/assessment-sessions`
- `GET /api/v1/assessment-sessions/{id}`
- `POST /api/v1/assessment-sessions/{id}/videos`
- `GET /api/v1/analysis-tasks/{id}`
- `POST /api/v1/analysis-tasks/{id}/retry`
- `GET /api/v1/analysis-results/{id}`
- `GET /api/v1/analysis-results/{id}/keypoints`
- `GET /api/v1/videos/{id}/file`
- `GET /api/v1/videos/{id}/annotated-file`
- `PATCH /api/v1/feedback-items/{id}`

本轮测试使用 45 帧短视频，上传后后台 MediaPipe 分析成功，返回 5 个动作阶段、45 帧关键点、评分结果和反馈建议。
