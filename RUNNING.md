# 本地运行说明

本文件记录项目集成后的启动方式。当前项目由多个模块并发实现，命令会在集成检查后更新。

## 后端

目标路径：

```powershell
cd "C:\Users\Administrator\Desktop\项目2\campus-sports-assessment\apps\api"
```

预期启动：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

健康检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8001/api/v1/health
```

也可以在项目根目录运行：

```powershell
.\start_backend.ps1
```

## 前端

目标路径：

```powershell
cd "C:\Users\Administrator\Desktop\项目2\campus-sports-assessment\apps\web"
```

预期启动：

```powershell
npm install
$env:VITE_API_BASE_URL = "http://127.0.0.1:8001/api/v1"
npm run dev -- --port 5174
```

默认访问：

```text
http://127.0.0.1:5174
```

也可以在项目根目录运行：

```powershell
.\start_frontend.ps1
```

## 一键启动

在项目根目录运行：

```powershell
.\start_all.ps1
```

当前验证通过的地址：

- 后端健康检查：`http://127.0.0.1:8001/api/v1/health`
- 前端教师后台：`http://127.0.0.1:5174`

## MediaPipe 资源

后端依赖已固定为：

```powershell
.\.venv\Scripts\python.exe -m pip install mediapipe==0.10.35
```

项目内置姿态模型：

```text
apps/api/models/pose_landmarker_lite.task
```

后端会优先读取该模型文件。为了兼容本机开发环境，也支持旁路读取：

```text
C:\Users\Administrator\Desktop\项目2\mediapipe-0.10.35\models\pose_landmarker_lite.task
```

不需要把完整 `mediapipe-0.10.35` 源码树放进本项目仓库。
