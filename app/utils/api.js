// API配置
// 公网地址 (Cloudflare Tunnel → Jetson Orin Nano，2026-09 更新)
const BASE_URL = 'https://lab2.chegjiaxi.xyz'

// WebSocket地址
const WS_URL = 'wss://lab2.chegjiaxi.xyz'

// 从本地存储读取用户配置的服务器地址
export const getServerUrl = () => {
  const savedUrl = uni.getStorageSync('serverUrl')
  return savedUrl || BASE_URL
}

// 获取WebSocket基础URL
export const getWebSocketUrl = () => {
  const savedUrl = uni.getStorageSync('serverUrl')
  if (savedUrl) {
    // 如果保存的是http地址，转换为ws
    return savedUrl.replace(/^http/, 'ws')
  }
  return WS_URL
}

// 请求封装
const request = (url, method = 'GET', data = {}) => {
  return new Promise((resolve, reject) => {
    const serverUrl = getServerUrl()
    uni.request({
      url: serverUrl + url,
      method,
      data,
      timeout: 15000,
      success: (res) => {
        if (res.statusCode === 200) {
          resolve(res.data)
        } else {
          reject(res)
        }
      },
      fail: (err) => {
        console.error('请求失败:', err)
        reject(err)
      }
    })
  })
}

// 设置服务器地址
export const setServerUrl = (url) => {
  uni.setStorageSync('serverUrl', url)
}

// 获取当前服务器地址
export const getCurrentServerUrl = () => {
  return getServerUrl()
}

// 获取累计统计
export const getTotalStats = () => {
  return request('/api/statistics/total')
}

// 获取今日统计
export const getTodayStats = () => {
  return request('/api/statistics/today')
}

// 获取最近记录
export const getRecentRecords = (limit = 20) => {
  return request(`/api/statistics/recent?limit=${limit}`)
}

// 测试服务器连接
export const testConnection = async () => {
  try {
    const result = await request('/api/statistics/total')
    return { success: true, data: result }
  } catch (e) {
    return { success: false, error: e }
  }
}

// 获取告警历史
export const getAlarmHistory = (limit = 50, offset = 0) => {
  return request(`/api/alarm/history?limit=${limit}&offset=${offset}`)
}

// 获取最新告警
export const getLatestAlarms = (count = 10) => {
  return request(`/api/alarm/latest?count=${count}`)
}

// 获取告警总数
export const getAlarmCount = () => {
  return request('/api/alarm/count')
}

// ========== 工具归位检测相关API ==========

// 获取摄像头列表
export const getCameraList = () => {
  return request('/api/camera/list')
}

// 获取工具检测状态
export const getToolDetectionStatus = (cameraId) => {
  return request(`/api/tool-detection/status/${cameraId}`)
}

// 获取工具检测配置
export const getToolDetectionConfig = () => {
  return request('/api/tool-detection/config')
}

// 创建默认工具区域
export const createDefaultRegions = (cameraId) => {
  return request(`/api/tool-detection/create-default-regions/${cameraId}`, 'POST')
}

// 清除工具检测记忆
export const clearToolMemory = (cameraId, memType = 'all') => {
  return request(`/api/tool-detection/clear/${cameraId}?mem_type=${memType}`, 'POST')
}

// 获取工具区域列表
export const getToolRegions = (cameraId) => {
  return request(`/api/tool-detection/regions/${cameraId}`)
}

export default {
  setServerUrl,
  getCurrentServerUrl,
  getWebSocketUrl,
  getTotalStats,
  getTodayStats,
  getRecentRecords,
  testConnection,
  getAlarmHistory,
  getLatestAlarms,
  getAlarmCount,
  getCameraList,
  getToolDetectionStatus,
  getToolDetectionConfig,
  createDefaultRegions,
  clearToolMemory,
  getToolRegions
}
