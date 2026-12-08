# 项目说明

本仓库包含实验/学习用途的多部分项目：

- `app/`、`frontend/`：前端应用（React + TypeScript + Vite）
- `backend/`：后端服务（Python）
- `roi/`、`tools/`、`scripts/`：ROI 处理与工具脚本
- `docs/`、`deploy/`：文档与部署配置
- `模型/`：模型文件
- `archive/`、`artifacts/`、`logs/`：归档、运行产物与日志（部分已忽略）

## 使用

各子目录通常包含自己的依赖说明。前端一般流程：

```bash
cd frontend
npm install
npm run dev
```

后端一般流程（视具体框架而定）：

```bash
cd backend
pip install -r requirements.txt
```
