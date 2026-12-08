# 实验室安全检测系统

基于 YOLO 目标检测的实验室安全监控平台。后端用 FastAPI 做实时视频推理，识别危险行为（火焰、吸烟、跌倒、烟雾等）与工具归位状态，联动 PLC 输出信号，并把指标与报警上报到 InfluxDB，供大屏查看。前端提供 Web 管理界面和 uni-app 移动端。

- 主检测模型：YOLOv26n（11 类，640 输入）
- 补充模型：YOLOv13n（工具类，每 8 帧一次）+ YOLOv26n 1280（远距离小目标，每 8 帧一次），双模型 ensemble 融合
- API 服务默认端口：`8000`，接口文档：`http://<host>:8000/docs`

---

## 功能特性

- **实时视频检测**：支持 RTSP 摄像头，WebSocket 推送视频帧与检测结果
- **危险行为识别**：火焰、吸烟、跌倒、烟雾，触发报警并联动 PLC
- **工具归位检测**：万用表、尖嘴钳、螺丝刀、剥线钳等，状态写入 PLC 寄存器
- **在线阈值配置**：前端可调各类别置信度，持久化到 `backend/data/thresholds.json`
- **开机无头检测**：无需前端连接，后端持续推理、统计、报警
- **平台上报**：指标定时写入 + 报警事件实时推送到板载 InfluxDB
- **多端访问**：Web 管理端 + uni-app 移动端 + Cloudflare 隧道公网入口

---

## 项目结构

| 目录 | 说明 |
| --- | --- |
| `backend/` | FastAPI 后端：摄像头管理、YOLO 推理、报警、统计、PLC、InfluxDB 上报 |
| `frontend/` | Web 前端：React 18 + TypeScript + Vite + Ant Design + Recharts |
| `app/` | 移动端：uni-app（Vue）项目，依赖 uview-plus |
| `roi/` | ROI 区域算法与自测脚本 |
| `tools/` | 运维/诊断/推送脚本（部署、模型推送、连接检查等） |
| `scripts/` | PLC 代理、报警测试等辅助脚本 |
| `deploy/` | 部署脚本：Jetson Orin Nano、RK3588、Cloudflare 隧道配置 |
| `docs/` | 答辩材料、项目说明文档（Markdown / PDF / HTML） |
| `模型/` | 模型权重与训练结果（大文件，部分未纳入 Git） |
| `archive/` | 历史诊断脚本与归档资料 |
| `artifacts/`、`logs/` | 运行时产物与日志（已部分忽略） |
| `labels.yaml` | 检测类别定义（中英文名称、危险类、工具类等） |

---

## 技术栈

- **后端**：Python 3.8+、FastAPI、uvicorn、onnxruntime、OpenCV、SQLAlchemy、python-snap7
- **前端**：React 18、TypeScript、Vite 5、Ant Design 5、Recharts、axios
- **移动端**：uni-app（Vue）、uview-plus
- **推理**：YOLOv26n / YOLOv13n ONNX 模型
- **存储/联动**：SQLite（告警数据）、InfluxDB（指标）、Modbus TCP（汇川 H5U PLC）

---

## 快速开始

### 环境要求

- Python 3.8+
- Node.js 18+
- 模型文件（见下方「模型文件」说明）

### 1. 后端

```bash
cd backend
pip install -r requirements.txt
python -m app.main
```

启动后访问 `http://localhost:8000/docs` 查看 API 文档。后端会在启动时自动预加载模型、连接已保存的摄像头、启动无头检测与 InfluxDB 上报。

### 2. Web 前端

```bash
cd frontend
npm install
npm run dev
```

后端地址在 `frontend/.env` 中配置（`VITE_BACKEND_HOST`），默认指向 `192.168.10.36`。构建生产版本用 `npm run build`。

### 3. 移动端（uni-app）

用 HBuilderX 打开 `app/` 目录运行，或按 uni-app  CLI 流程编译。

---

## 模型文件

模型与大数据文件未纳入 Git（见 `.gitignore`）。要从零运行，需自行准备以下文件并放到 `模型/` 目录：

| 文件 | 用途 |
| --- | --- |
| `模型/yolov26n_best.onnx` | 主检测模型（640 输入，11 类） |
| `模型/yolov13n_best.onnx` | 工具类补充模型 |
| `模型/yolov26n_best_1280.onnx` | 远距离小目标补充模型（1280 输入） |

类别顺序与阈值定义见 `labels.yaml` 和 `backend/app/config.py`。

---

## 配置说明

所有核心配置集中在 `backend/app/config.py`：

- **模型与推理**：模型路径、输入尺寸、置信度/NMS 阈值、各类别阈值、双模型 ensemble 开关
- **摄像头**：RTSP 超时、跳帧
- **PLC**：Modbus IP/端口、寄存器地址（D680 吸烟 / D681 火情 / D682 工具归位）、信号防抖
- **InfluxDB**：上报地址、数据库、写入间隔
- **隧道域名**：Web / InfluxDB 的 Cloudflare 公网入口
- **报警**：声音开关、日志路径

---

## 部署

`deploy/` 目录提供针对边缘设备的部署脚本：

- `deploy/jetson/`：Jetson Orin Nano 部署（环境准备、后端服务、Nginx、InfluxDB、看门狗、隧道）
- `deploy/rk3588/`：RK3588 板卡部署（RKNN 转换、NPU 升级、服务脚本）
- `deploy/tunnel/`：Cloudflare 隧道配置

---

## 注意事项

- `.gitignore` 已忽略 `node_modules/`、`dist/`、日志、`*.onnx`、`*.whl`、`*.rar` 等大文件/生成物，克隆后需按上文补齐模型文件。
- 类别阈值在前端调整后会写入 `backend/data/thresholds.json`，运行时以该文件为准；修改 `config.py` 中的 `CLASS_THRESHOLDS` 只影响默认值。
