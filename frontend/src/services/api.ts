import axios from 'axios'

// Base URL: 默认同源相对路径 '/api'——生产由板载 nginx 反代 /api→:8000，
// 自动跟随浏览器当前 host（LAN 板 IP 或隧道域名），无需硬编码 IP；
// 如需跨域直连某块板，可在 .env 设 VITE_API_BASE=http://<ip>:8000/api 覆盖。
const api = axios.create({
  baseURL: (import.meta as any).env?.VITE_API_BASE || '/api',
  timeout: 10000,
})

// 摄像头相关API
export const cameraApi = {
  connect: (rtspUrl: string, name: string) =>
    api.post('/camera/connect', { rtsp_url: rtspUrl, name }),
  
  list: () => api.get('/camera/list'),
  
  get: (id: string) => api.get(`/camera/${id}`),
  
  disconnect: (id: string) => api.delete(`/camera/${id}`),
}

// 检测相关API
export const detectionApi = {
  start: (cameraId: string, enableAlarm: boolean = true) =>
    api.post('/detection/start', { camera_id: cameraId, enable_alarm: enableAlarm }),
  
  stop: (cameraId: string) => api.post(`/detection/stop/${cameraId}`),
  
  getStatus: (cameraId: string) => api.get(`/detection/status/${cameraId}`),

  // 运行时全局阈值(报警/统计/PLC 链路 + v13 补充路)，后端持久化重启不丢
  getThresholds: () => api.get('/detection/thresholds'),

  updateThresholds: (data: {
    class_thresholds?: Record<string, number>
    ensemble_tool_conf?: number
  }) => api.put('/detection/thresholds', data),
}

// 报警相关API
export const alarmApi = {
  getHistory: (params?: { limit?: number; offset?: number; class_name?: string; level?: string }) =>
    api.get('/alarm/history', { params }),
  
  getLatest: (count: number = 10) => api.get(`/alarm/latest?count=${count}`),
  
  getCount: () => api.get('/alarm/count'),
  
  clearHistory: () => api.delete('/alarm/history'),
  
  setSound: (enabled: boolean) => api.post(`/alarm/sound/${enabled}`),
  
  setLog: (enabled: boolean) => api.post(`/alarm/log/${enabled}`),
}

// 统计相关API
export const statisticsApi = {
  get: () => api.get('/statistics'),
}

// 系统/服务状态 API
export const systemApi = {
  getInfo: () => api.get('/system/info'),
  getServiceStatus: () => api.get('/system/service_status'),
}

export default api
