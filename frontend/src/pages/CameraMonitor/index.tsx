import { useState, useEffect, useRef, useCallback, useMemo } from 'react'
import { Card, Button, Input, Space, message, Tag, Table, Badge, Row, Col, Slider, Collapse, Popconfirm } from 'antd'
import {
  VideoCameraOutlined,
  PlayCircleOutlined,
  AlertOutlined,
  SettingOutlined,
  BarChartOutlined,
} from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import { AreaChart, Area, ResponsiveContainer, Tooltip as ReTooltip } from 'recharts'
import './CameraMonitor.css'

interface Camera {
  id: string
  name: string
  rtsp_url: string
  status: string
  connected_at: string | null
}

interface Detection {
  class_id: number
  class_name: string
  class_name_zh: string
  confidence: number
  bbox: number[]
  is_danger: boolean
}

// 检测类别配置（YOLO26s，11类，id 与顺序须与 labels.yaml 严格一致）
const DETECTION_CLASSES = [
  { id: 0, name: 'flame', nameZh: '火焰', isDanger: true },
  { id: 1, name: 'flipflop', nameZh: '拖鞋', isDanger: false },
  { id: 2, name: 'multimeter', nameZh: '万用表', isDanger: false },
  { id: 3, name: 'longnosepliers', nameZh: '尖嘴钳', isDanger: false },
  { id: 4, name: 'screwdriver', nameZh: '螺丝刀', isDanger: false },
  { id: 5, name: 'fall', nameZh: '跌倒', isDanger: true },
  { id: 6, name: 'smoking', nameZh: '吸烟', isDanger: true },
  { id: 7, name: 'wirestripper', nameZh: '剥线钳', isDanger: false },
  { id: 8, name: 'smoke', nameZh: '烟雾', isDanger: true },
  { id: 9, name: 'head', nameZh: '头部', isDanger: false },
  { id: 10, name: 'helmet', nameZh: '安全帽', isDanger: false },
]

// 默认按类别置信度阈值（须与后端 config.py CLASS_THRESHOLDS 同步：安全类 0.50，工具类/拖鞋 0.35-0.40）
const DEFAULT_CLASS_THRESHOLDS: Record<number, number> = {
  0: 0.50, 1: 0.35, 2: 0.35, 3: 0.40, 4: 0.35,
  5: 0.50, 6: 0.50, 7: 0.40, 8: 0.50, 9: 0.50, 10: 0.50,
}

const CameraMonitor = () => {
  const [rtspUrl, setRtspUrl] = useState('')
  const [cameraName, setCameraName] = useState('RTSP摄像头')
  const [cameras, setCameras] = useState<Camera[]>([])
  const [selectedCamera, setSelectedCamera] = useState<Camera | null>(null)
  const [isDetecting, setIsDetecting] = useState(false)
  const [detections, setDetections] = useState<Detection[]>([])
  const [hasDanger, setHasDanger] = useState(false)
  const [dangerTypes, setDangerTypes] = useState<string[]>([])
  const [loading, setLoading] = useState(false)
  
  // 永久统计数据
  const [totalStats, setTotalStats] = useState<{total: number, danger: number, safe: number, categories: Record<string, number>}>({
    total: 0,
    danger: 0,
    safe: 0,
    categories: {}
  })
  
  // 置信度阈值配置
  const [classThresholds, setClassThresholds] = useState<Record<number, number>>({
    ...DEFAULT_CLASS_THRESHOLDS,
  })
  // v13 补充路阈值(工具/吸烟等域差距类, 全局生效)
  const [v13Conf, setV13Conf] = useState<number>(0.20)

  const videoRef = useRef<HTMLImageElement>(null)
  const wsRef = useRef<WebSocket | null>(null)
  const frameCountRef = useRef<number>(0)
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const reconnectAttemptsRef = useRef<number>(0)
  const isDetectingRef = useRef<boolean>(false)
  const thresholdTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const pendingThresholdsRef = useRef<Record<number, number> | null>(null)

  // 趋势图数据（最近60秒的检测计数）
  const [trendData, setTrendData] = useState<{t: string, v: number}[]>([])
  const trendCountRef = useRef(0)
  const trendTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  // 帧驱动状态的变化检测/节流引用：避免每帧 setState 触发整页(表格/滑块/图表)重渲染
  const lastDetSigRef = useRef<string>('')
  const lastDangerRef = useRef<boolean>(false)
  const lastDetUpdateRef = useRef<number>(0)

  // 每秒记录一次检测帧数到趋势数据
  useEffect(() => {
    trendTimerRef.current = setInterval(() => {
      const now = new Date()
      const label = `${String(now.getMinutes()).padStart(2, '0')}:${String(now.getSeconds()).padStart(2, '0')}`
      setTrendData(prev => {
        const next = [...prev, { t: label, v: trendCountRef.current }]
        trendCountRef.current = 0
        return next.length > 60 ? next.slice(-60) : next
      })
    }, 1000)
    return () => {
      if (trendTimerRef.current) clearInterval(trendTimerRef.current)
    }
  }, [])

  // 检测帧计数（被 ws onmessage 调用）
  const incrementTrendCount = useCallback(() => {
    trendCountRef.current += 1
  }, [])

  // 获取摄像头列表
  const fetchCameras = async () => {
    try {
      const res = await fetch('/api/camera/list')
      const data = await res.json()
      setCameras(data.cameras || [])
    } catch (error) {
      console.error('获取摄像头列表失败:', error)
    }
  }

  // 获取永久统计数据
  const fetchTotalStats = async () => {
    try {
      const res = await fetch('/api/statistics/total')
      const data = await res.json()
      setTotalStats(data)
    } catch (error) {
      console.error('获取统计数据失败:', error)
    }
  }

  useEffect(() => {
    fetchCameras()
    fetchTotalStats()
    return () => {
      // 清理WebSocket连接和重连定时器
      isDetectingRef.current = false
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current)
      }
      if (wsRef.current) {
        wsRef.current.onclose = null
        wsRef.current.close()
      }
    }
  }, [])

  // 连接摄像头
  const handleConnect = async () => {
    if (!rtspUrl) {
      message.warning('请输入RTSP地址')
      return
    }

    setLoading(true)
    try {
      const res = await fetch('/api/camera/connect', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rtsp_url: rtspUrl, name: cameraName }),
      })
      const data = await res.json()
      if (res.ok) {
        message.success('摄像头连接成功')
        setSelectedCamera(data)
        fetchCameras()
      } else {
        message.error(data.detail || '连接失败')
      }
    } catch (error) {
      message.error('连接失败')
    } finally {
      setLoading(false)
    }
  }

  // 断开摄像头
  const handleDisconnect = async (cameraId: string) => {
    try {
      const res = await fetch(`/api/camera/${cameraId}`, { method: 'DELETE' })
      if (res.ok) {
        message.success('已断开连接')
        if (selectedCamera?.id === cameraId) {
          setSelectedCamera(null)
          setIsDetecting(false)
          if (wsRef.current) wsRef.current.close()
        }
        fetchCameras()
      }
    } catch (error) {
      message.error('断开失败')
    }
  }

  // 删除摄像头
  const handleDelete = async (cameraId: string) => {
    try {
      const res = await fetch(`/api/camera/${cameraId}/delete`, { method: 'DELETE' })
      if (res.ok) {
        message.success('摄像头已删除')
        if (selectedCamera?.id === cameraId) {
          setSelectedCamera(null)
          setIsDetecting(false)
          if (wsRef.current) wsRef.current.close()
        }
        fetchCameras()
      } else {
        const data = await res.json()
        message.error(data.detail || '删除失败')
      }
    } catch (error) {
      message.error('删除失败')
    }
  }

  // 开始检测
  const startDetection = () => {
    if (!selectedCamera) return

    setIsDetecting(true)
    isDetectingRef.current = true
    reconnectAttemptsRef.current = 0
    setDetections([])
    setHasDanger(false)
    setDangerTypes([])

    connectDetectionWs()
  }

  // 建立WebSocket连接（支持自动重连）
  const connectDetectionWs = () => {
    if (!selectedCamera || !isDetectingRef.current) return

    // 清理之前的WebSocket
    if (wsRef.current) {
      wsRef.current.onclose = null
      wsRef.current.close()
    }

    const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(`${wsProtocol}//${window.location.host}/api/detection/stream/${selectedCamera.id}`)
    
    ws.onopen = () => {
      console.log('[Detection] WebSocket已连接')
      reconnectAttemptsRef.current = 0
      // 连接成功后发送置信度阈值配置
      ws.send(JSON.stringify({
        type: 'config',
        class_thresholds: classThresholds
      }))
    }
    
    ws.onmessage = (event) => {
      const data = JSON.parse(event.data)
      if (data.error) {
        // 后端拒绝并发连接，延迟更久再重试
        console.warn('[Detection] 后端拒绝:', data.error)
        ws.close()
        return
      }
      if (data.type === 'detection') {
        // 视频帧直接写 DOM，不触发 React 重渲染（保持满帧流畅）
        if (videoRef.current) {
          videoRef.current.src = `data:image/jpeg;base64,${data.frame}`
        }
        frameCountRef.current += 1
        incrementTrendCount()

        // 检测状态：变化检测 + 8fps 节流。危险变化立即更新，普通检测变化限流，
        // 避免每帧 setState 触发整页(趋势图/滑块/表格)重渲染导致 UI 卡顿。
        const dets: Detection[] = data.detections || []
        const hd: boolean = data.has_danger || false
        const sig = dets.map(d => `${d.class_id}:${d.confidence.toFixed(2)}:${d.is_danger ? 1 : 0}`).join('|')
        const now = (typeof performance !== 'undefined' ? performance.now() : Date.now())
        if (hd !== lastDangerRef.current || (sig !== lastDetSigRef.current && now - lastDetUpdateRef.current >= 125)) {
          lastDetSigRef.current = sig
          lastDangerRef.current = hd
          lastDetUpdateRef.current = now
          setDetections(dets)
          setHasDanger(hd)
          setDangerTypes(data.danger_types || [])
        }

        if (frameCountRef.current % 30 === 0) {
          fetchTotalStats()
        }
      } else if (data.type === 'frame') {
        if (videoRef.current) {
          videoRef.current.src = `data:image/jpeg;base64,${data.frame}`
        }
      }
    }

    ws.onerror = (error) => {
      console.error('[Detection] WebSocket错误:', error)
    }

    ws.onclose = () => {
      console.log('[Detection] WebSocket断开')
      // 如果仍在检测中，自动重连
      if (isDetectingRef.current) {
        const attempt = reconnectAttemptsRef.current
        const delay = Math.min(2000 * Math.pow(1.5, attempt), 15000) // 2s, 3s, 4.5s... 最大15s
        reconnectAttemptsRef.current += 1
        console.log(`[Detection] ${delay/1000}s后重连 (第${attempt + 1}次)`)
        reconnectTimerRef.current = setTimeout(() => {
          connectDetectionWs()
        }, delay)
      } else {
        setIsDetecting(false)
      }
    }

    wsRef.current = ws
  }

  // 停止检测
  const stopDetection = () => {
    isDetectingRef.current = false
    // 清理重连定时器
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current)
      reconnectTimerRef.current = null
    }
    // 清理防抖定时器
    if (thresholdTimerRef.current) {
      clearTimeout(thresholdTimerRef.current)
      thresholdTimerRef.current = null
    }
    if (wsRef.current) {
      wsRef.current.onclose = null  // 阻止触发重连
      wsRef.current.close()
    }
    setIsDetecting(false)
    setDetections([])
    setHasDanger(false)
    setDangerTypes([])
  }

  // 更新类别阈值（带防抖，避免拖滑块时刷屏）
  const updateClassThreshold = (classId: number, value: number) => {
    setClassThresholds(prev => {
      const newThresholds = { ...prev, [classId]: value }
      pendingThresholdsRef.current = newThresholds
      // 防抖：300ms后才发送，期间只更新状态
      if (thresholdTimerRef.current) clearTimeout(thresholdTimerRef.current)
      thresholdTimerRef.current = setTimeout(() => {
        if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN && pendingThresholdsRef.current) {
          wsRef.current.send(JSON.stringify({
            type: 'config',
            class_thresholds: pendingThresholdsRef.current
          }))
          pendingThresholdsRef.current = null
        }
      }, 300)
      return newThresholds
    })
  }

  // 重置所有阈值
  const resetThresholds = () => {
    const thresholds: Record<number, number> = { ...DEFAULT_CLASS_THRESHOLDS }
    setClassThresholds(thresholds)
    // 发送重置后的阈值到后端
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({
        type: 'config',
        class_thresholds: thresholds
      }))
    }
  }

  // 从后端读取全局阈值(报警/统计/PLC 链路, 持久化值), 同步到本页滑块; silent=挂载时静默加载不弹提示
  const loadGlobalThresholds = async (silent: boolean = false) => {
    try {
      const res = await fetch('/api/detection/thresholds')
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      const ct: Record<number, number> = {}
      Object.entries(data.class_thresholds || {}).forEach(([k, v]) => { ct[Number(k)] = Number(v) })
      if (Object.keys(ct).length > 0) {
        setClassThresholds(ct)
        // 若检测流已连接, 立即下发使当前画面同步生效
        if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
          wsRef.current.send(JSON.stringify({ type: 'config', class_thresholds: ct }))
        }
      }
      if (typeof data.ensemble_tool_conf === 'number') setV13Conf(data.ensemble_tool_conf)
      if (!silent) message.success('已读取全局阈值')
    } catch {
      if (!silent) message.error('读取全局阈值失败')
    }
  }

  // 把当前滑块值保存为全局阈值(报警/统计/PLC 链路, 后端持久化重启不丢)
  const saveGlobalThresholds = async () => {
    try {
      const ct: Record<string, number> = {}
      Object.entries(classThresholds).forEach(([k, v]) => { ct[k] = v })
      const res = await fetch('/api/detection/thresholds', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ class_thresholds: ct, ensemble_tool_conf: v13Conf }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      message.success('已保存为全局阈值(报警/统计/PLC 生效, 重启不丢)')
    } catch {
      message.error('保存全局阈值失败')
    }
  }

  // v13 补充路阈值: 防抖后直接保存到后端(全局生效并持久化)
  const v13TimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const updateV13Conf = (value: number) => {
    setV13Conf(value)
    if (v13TimerRef.current) clearTimeout(v13TimerRef.current)
    v13TimerRef.current = setTimeout(() => {
      fetch('/api/detection/thresholds', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ensemble_tool_conf: value }),
      }).catch(() => message.error('v13 补充阈值保存失败'))
    }, 500)
  }

  // 挂载时读取后端持久化的全局阈值, 保证滑块与报警链路一致
  useEffect(() => {
    loadGlobalThresholds(true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // 摄像头列表表格列定义
  const columns: ColumnsType<Camera> = [
    {
      title: '摄像头名称',
      dataIndex: 'name',
      key: 'name',
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      render: (status: string) => (
        <Badge
          status={status === 'connected' ? 'success' : status === 'connecting' ? 'processing' : 'error'}
          text={status === 'connected' ? '已连接' : status === 'connecting' ? '连接中' : '断开'}
        />
      ),
    },
    {
      title: 'RTSP地址',
      dataIndex: 'rtsp_url',
      key: 'rtsp_url',
      ellipsis: true,
    },
    {
      title: '操作',
      key: 'action',
      width: 180,
      render: (_, record) => (
        <Space size="small">
          <Button
            type="link"
            size="small"
            onClick={() => setSelectedCamera(record)}
            disabled={record.status !== 'connected'}
          >
            选择
          </Button>
          <Button type="link" size="small" danger onClick={() => handleDisconnect(record.id)}>
            断开
          </Button>
          <Popconfirm
            title="确认删除"
            description="确定要删除这个摄像头吗？"
            onConfirm={() => handleDelete(record.id)}
            okText="确定"
            cancelText="取消"
          >
            <Button type="link" size="small" danger>删除</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  // 趋势图独立 memo：仅当 trendData 变化(约1次/秒)才重绘，避免每帧检测更新拖动 recharts 重渲染
  const trendChartEl = useMemo(() => (
    trendData.length > 1 ? (
      <div className="trend-chart-section">
        <div className="trend-label">实时检测频率</div>
        <div className="trend-chart-wrapper">
          <ResponsiveContainer width="100%" height={80}>
            <AreaChart data={trendData} margin={{ top: 2, right: 2, bottom: 2, left: 2 }}>
              <defs>
                <linearGradient id="trendGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#1890ff" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#1890ff" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <Area type="monotone" dataKey="v" stroke="#1890ff" fill="url(#trendGrad)" strokeWidth={1.5} dot={false} animationDuration={0} />
              <ReTooltip
                formatter={(value) => [`${value} fps`, '检测帧率']}
                contentStyle={{ fontSize: 11, borderRadius: 6, border: 'none', boxShadow: '0 2px 8px rgba(0,0,0,0.12)' }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    ) : null
  ), [trendData])

  return (
    <div className="camera-monitor">
      <Row gutter={16}>
        {/* 左侧：摄像头列表和连接 */}
        <Col xs={24} lg={6}>
          <Card title="摄像头管理" className="camera-list-card">
            <Space direction="vertical" style={{ width: '100%' }} size="middle">
              <Input
                placeholder="RTSP地址 (如: rtsp://192.168.1.100:554/stream)"
                value={rtspUrl}
                onChange={(e) => setRtspUrl(e.target.value)}
              />
              <Input
                placeholder="摄像头名称"
                value={cameraName}
                onChange={(e) => setCameraName(e.target.value)}
              />
              <Button
                type="primary"
                icon={<VideoCameraOutlined />}
                onClick={handleConnect}
                loading={loading}
                block
              >
                连接摄像头
              </Button>
            </Space>

            <Table
              columns={columns}
              dataSource={cameras}
              rowKey="id"
              size="small"
              pagination={false}
              style={{ marginTop: 16 }}
            />
          </Card>

          {/* 检测设置 */}
          <Card 
            title={
              <Space>
                <SettingOutlined />
                <span>检测设置</span>
              </Space>
            }
            className="threshold-card"
            style={{ marginTop: 16 }}
          >
            <Collapse
              ghost
              items={[
                {
                  key: '1',
                  label: '置信度阈值调节',
                  children: (
                    <>
                      <div style={{ marginBottom: 8, display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                        <Button size="small" onClick={() => loadGlobalThresholds()}>读取全局</Button>
                        <Popconfirm
                          title="保存为全局阈值？"
                          description="将影响报警/统计/PLC 链路，重启后仍生效"
                          onConfirm={saveGlobalThresholds}
                          okText="保存"
                          cancelText="取消"
                        >
                          <Button size="small" type="primary">保存为全局阈值</Button>
                        </Popconfirm>
                        <Button size="small" onClick={resetThresholds}>重置</Button>
                      </div>
                      <div className="threshold-list">
                        {DETECTION_CLASSES.map(cls => (
                          <div key={cls.id} className="threshold-item">
                            <div className="threshold-label">
                              <span className={`class-name ${cls.isDanger ? 'danger' : ''}`}>
                                {cls.nameZh}
                              </span>
                              {cls.isDanger && <Tag color="error" style={{ marginLeft: 4 }}>危险</Tag>}
                            </div>
                            <div className="threshold-slider">
                              <Slider
                                min={0}
                                max={100}
                                step={1}
                                value={(classThresholds[cls.id] || 0) * 100}
                                onChange={(value) => updateClassThreshold(cls.id, value / 100)}
                                tooltip={{ formatter: (value) => `${value}%` }}
                              />
                              <span className="threshold-value">
                                {((classThresholds[cls.id] || 0) * 100).toFixed(0)}%
                              </span>
                            </div>
                          </div>
                        ))}
                        {/* v13 补充路阈值: 控工具/吸烟等域差距类的补充检出, 拖动即自动保存全局生效 */}
                        <div className="threshold-item">
                          <div className="threshold-label">
                            <span className="class-name">v13补充阈值</span>
                            <Tag color="blue" style={{ marginLeft: 4 }}>工具/吸烟</Tag>
                          </div>
                          <div className="threshold-slider">
                            <Slider
                              min={5}
                              max={80}
                              step={1}
                              value={Math.round(v13Conf * 100)}
                              onChange={(value) => updateV13Conf((value as number) / 100)}
                              tooltip={{ formatter: (value) => `${value}%` }}
                            />
                            <span className="threshold-value">
                              {(v13Conf * 100).toFixed(0)}%
                            </span>
                          </div>
                        </div>
                      </div>
                      <div style={{ marginTop: 8, fontSize: 12, opacity: 0.65 }}>
                        滑块实时作用于当前画面；点“保存为全局阈值”后报警/统计/PLC 链路同步生效且重启不丢。v13补充阈值拖动即自动保存。
                      </div>
                    </>
                  ),
                },
              ]}
            />
          </Card>
        </Col>

        {/* 右侧：视频监控和检测结果 */}
        <Col xs={24} lg={18}>
          <div className="video-wrapper">
            {/* 视频区域 */}
            <Card
              title={
                <Space>
                  <span>实时监控</span>
                  {selectedCamera && (
                    <Tag color="blue">{selectedCamera.name}</Tag>
                  )}
                </Space>
              }
              extra={
                <Space>
                  {hasDanger && (
                    <Tag color="error" icon={<AlertOutlined />} className="danger-tag">
                      危险: {dangerTypes.join(', ')}
                    </Tag>
                  )}
                  {isDetecting ? (
                    <Button danger onClick={stopDetection}>
                      停止检测
                    </Button>
                  ) : (
                    <Button
                      type="primary"
                      icon={<PlayCircleOutlined />}
                      onClick={startDetection}
                      disabled={!selectedCamera}
                    >
                      开始检测
                    </Button>
                  )}
                </Space>
              }
              className="video-card"
            >
              <div className={`video-container ${hasDanger ? 'danger' : ''}`}>
                {selectedCamera && isDetecting ? (
                  <img ref={videoRef} alt="视频流" className="video-stream" />
                ) : selectedCamera ? (
                  <div className="no-video">
                    <VideoCameraOutlined style={{ fontSize: 64, color: '#d9d9d9' }} />
                    <p>请点击开始检测</p>
                  </div>
                ) : (
                  <div className="no-video">
                    <VideoCameraOutlined style={{ fontSize: 64, color: '#d9d9d9' }} />
                    <p>请先连接摄像头</p>
                  </div>
                )}
                {hasDanger && (
                  <div className="danger-overlay">
                    <AlertOutlined className="danger-icon" />
                    <span>检测到危险: {dangerTypes.join(', ')}</span>
                  </div>
                )}
              </div>
            </Card>

            {/* 右侧面板：检测物品 + 统计 */}
            <div className="right-panel">
              {/* 检测物品显示区域 */}
              <Card
                title="检测物品"
                className="detection-panel-card"
              >
                <div className="detection-panel">
                  {detections.length > 0 ? (
                    <div className="detection-item-list">
                      {detections.map((det, idx) => (
                        <div
                          key={idx}
                          className={`detection-item ${det.is_danger ? 'danger' : 'safe'}`}
                        >
                          <div className="item-header">
                            <span className="item-name">{det.class_name_zh}</span>
                            {det.is_danger && (
                              <Tag color="error" icon={<AlertOutlined />}>危险</Tag>
                            )}
                          </div>
                          <div className="item-confidence">
                            <div 
                              className="confidence-bar"
                              style={{ width: `${det.confidence * 100}%` }}
                            />
                            <span className="confidence-text">
                              {(det.confidence * 100).toFixed(0)}%
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="no-detection">
                      <VideoCameraOutlined style={{ fontSize: 32, color: '#d9d9d9' }} />
                      <p>暂无检测结果</p>
                    </div>
                  )}
                </div>
              </Card>

              {/* 统计面板 */}
              <Card 
                title={
                  <Space>
                    <BarChartOutlined />
                    <span>检测统计</span>
                  </Space>
                }
                extra={
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    {isDetecting && trendData.length > 1 && (
                      <span className="trend-live-dot" />
                    )}
                    <Popconfirm
                    title="确认清除"
                    description="确定要清除所有统计数据吗？此操作不可恢复！"
                    onConfirm={async () => {
                      try {
                        const res = await fetch('/api/statistics/clear', { method: 'DELETE' })
                        const data = await res.json()
                        if (data.message === '统计数据已清除') {
                          message.success(`已清除 ${data.deleted_records} 条记录`)
                          fetchTotalStats()
                        } else {
                          message.error('清除失败')
                        }
                      } catch {
                        message.error('清除失败')
                      }
                    }}
                    okText="确认清除"
                    cancelText="取消"
                    okButtonProps={{ danger: true }}
                  >
                    <Button size="small" danger>清除统计</Button>
                  </Popconfirm>
                  </div>
                }
                className="stats-panel-card"
                style={{ marginTop: 16 }}
              >
                <Collapse
                  ghost
                  items={[
                    {
                      key: '1',
                      label: '统计数据',
                      children: (
                        <div className="stats-panel">
                          {/* 趋势图（已用 useMemo 隔离，不随每帧检测重渲染） */}
                          {trendChartEl}
                          
                          {/* 累计总数 */}
                          <div className="stat-item total">
                            <span className="stat-label">累计检测</span>
                            <span className="stat-value">{totalStats.total}</span>
                          </div>
                          
                          {/* 危险物品 */}
                          <div className="stat-item danger">
                            <span className="stat-label">危险物品</span>
                            <span className="stat-value">{totalStats.danger}</span>
                          </div>
                          
                          {/* 安全物品 */}
                          <div className="stat-item safe">
                            <span className="stat-label">安全物品</span>
                            <span className="stat-value">{totalStats.safe}</span>
                          </div>
                          
                          {/* 按类别统计 */}
                          {Object.entries(totalStats.categories).length > 0 && (
                            <>
                              <div className="stat-divider">类别统计</div>
                              {(() => {
                                const dangerClasses = ['火焰', '跌倒', '吸烟'];
                                return Object.entries(totalStats.categories).map(([name, count]) => {
                                  const isDanger = dangerClasses.includes(name);
                                  return (
                                    <div key={name} className={`stat-item ${isDanger ? 'danger' : 'safe'}`}>
                                      <span className="stat-label">{name}</span>
                                      <span className="stat-value">{count}</span>
                                    </div>
                                  );
                                });
                              })()}
                            </>
                          )}
                        </div>
                      ),
                    },
                  ]}
                />
              </Card>
            </div>
          </div>
        </Col>
      </Row>
    </div>
  )
}

export default CameraMonitor
