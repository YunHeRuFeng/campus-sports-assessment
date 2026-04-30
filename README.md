# 校园体育动作规范评估与教学辅助系统

基于 `mediapipe-0.10.35` 的单目视频 2D 姿态分析教师后台。系统最终面向多个校园体育动作，首期 MVP 以立定跳远为完整闭环样例。

## 项目定位

- 中间分析区：2D 视频骨架叠加 / 2D 平面骨架，不做 3D mesh。
- 产品形态：学校体育老师使用的桌面评估后台。
- 技术底座：FastAPI + Vue 3 + MediaPipe Pose。
- 评估方式：规则评分优先，后续可接轻量模型。
- 目标产出：动作阶段、关键指标、规范评分、教学建议、学生与班级档案。

## 目录

```text
campus-sports-assessment/
  apps/
    api/              # FastAPI 后端
      models/         # MediaPipe PoseLandmarker 模型文件
    web/              # Vue 3 教师后台
  docs/               # 从 campus-sports-planning 同步的规划文档
  storage/
    videos/           # 原始视频
    annotated/        # 标注视频
    keypoints/        # 关键点 JSON
    reports/          # 导出报告
```

## 当前实现分工

- 后端：`apps/api`
- 算法：`apps/api/app/algorithms`、`apps/api/app/workers`
- 前端：`apps/web`
- 规划：`docs`

## 开发原则

1. 立定跳远是 MVP，不是系统上限。
2. 数据结构和 API 必须保留多项目扩展能力。
3. 所有评分都要可解释，不能只给黑盒分数。
4. 前端必须保持教师后台风格。
5. MediaPipe 输出用于 2D 骨架、阶段识别和指标曲线。

## MediaPipe 说明

项目后端依赖 `mediapipe==0.10.35`，见 `apps/api/requirements.txt`。
姿态模型文件已放在：

```text
apps/api/models/pose_landmarker_lite.task
```

后端默认优先读取该模型文件；如果本地存在同级目录 `mediapipe-0.10.35/models/pose_landmarker_lite.task`，也保留兼容读取能力。仓库没有上传完整 `mediapipe-0.10.35` 源码树，因为它是第三方依赖和本地构建环境，体积较大，实际运行只需要 pip 依赖和上述 `.task` 模型文件。

## 启动方式

后端和前端的具体启动命令由对应模块提供。集成完成后会补充为一键启动说明。
