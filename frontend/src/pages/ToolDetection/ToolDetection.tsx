import { useState, useRef, useEffect, useCallback } from 'react'
import { Button, Card, Tag, Space, message, Modal, InputNumber, Form, Divider, Input, Row, Col, Table, Badge } from 'antd'
import { 
  ToolOutlined, AlertOutlined, CheckCircleOutlined, 
  AimOutlined, SettingOutlined, ClearOutlined,
  VideoCameraOutlined, PlayCircleOutlined
} from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import axios from 'axios'
import './ToolDetection.css'

interface Detection {
  class_id: number
  class_name: string
  class_name_zh: string
  confidence: number
  bbox: number[]
  is_danger: boolean
}

interface ToolResult {
  timestamp: string
  frame_id: number
  unreturned_tools: string[]
  timeout_tools: string[]
  all_detected: string[]
  in_region: string[]
}

interface DetectionResult {
  type: string
  frame: string
  frame_id: number
  detections: Detection[]
  tool_result: ToolResult
  all_tool_classes?: string[]
  tool_class_names?: Record<string, string>
  marked_regions?: string[]
  timestamp: string
}

interface CameraInfo {
  id: string
  name: string
  rtsp_url: string
  status: string
}

// 工具图标映射
const toolIcons: Record<string, string> = {
  'multimeter': '📊',
  'longnosepliers': '🔧',
  'screwdriver': '🪛',
  'wirestripper': '🔧'
}

// 工具中文名映射
const toolNames: Record<string, string> = {
  'multimeter': '万用表',
  'longnosepliers': '尖嘴钳',
  'screwdriver': '螺丝刀',
  'wirestripper': '剥线钳'
}

// 获取工具显示名称（支持动态类别）
const getToolName = (cls: string, classNames?: Record<string, string>): string => {
  return classNames?.[cls] || toolNames[cls] || cls
}
const getToolIcon = (cls: string): string => {
  return toolIcons[cls] || '📦'
}

// === Jitter buffer 参数：抗 cloudflared 隧道传输抖动 ===
// 实测隧道使帧到达间隔 max 1186ms、302 次 >300ms 冻结(后端送帧 max 仅 163ms、send_json 从不阻塞)，
// 冻结诞生在隧道段。缓冲 TARGET_DELAY_MS 再定速播放可吸收 ≤ 该时长的停顿，代价是等量端到端延迟。
const JITTER_TARGET_DELAY_MS = 600   // 目标缓冲深度(ms)：实测权衡曲线拐点(p95 305→124ms、冻结-78%)，越大越抗停顿但延迟越高
const JITTER_MAX_QUEUE = 9           // 队列上限：超出丢最旧帧，把延迟封顶(≈9×播放间隔)
const JITTER_MIN_IV = 85             // 播放间隔下限(ms)
const JITTER_MAX_IV = 160            // 播放间隔上限(ms)

const ToolDetection = () => {
  const [cameras, setCameras] = useState<CameraInfo[]>([])
  const [selectedCamera, setSelectedCamera] = useState<string>('')
  const [isDetecting, setIsDetecting] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  
  // RTSP连接
  const [rtspUrl, setRtspUrl] = useState('')
  const [cameraName, setCameraName] = useState('RTSP摄像头')
  const [connecting, setConnecting] = useState(false)
  
  // 工具检测结果
  const [unreturnedTools, setUnreturnedTools] = useState<string[]>([])
  const [timeoutTools, setTimeoutTools] = useState<string[]>([])
  const [allDetected, setAllDetected] = useState<string[]>([])
  const [inRegion, setInRegion] = useState<string[]>([])
  const [markedRegions, setMarkedRegions] = useState<string[]>([])
  
  // 所有已配置的工具类别（从后端获取）
  const [allToolClasses, setAllToolClasses] = useState<string[]>([])
  const [toolClassNames, setToolClassNames] = useState<Record<string, string>>({})
  
  // 配置
  const [configVisible, setConfigVisible] = useState(false)
  const [config, setConfig] = useState({
    confidence: 30,
    scale: 10,
    link_mode: 0,
    timeout_seconds: 15,
    short_memory_frames: 5,
    max_memory_frames: 100,
    width_ratio: 0
  })
  
  const videoRef = useRef<HTMLImageElement>(null)
  const wsRef = useRef<WebSocket | null>(null)
  // 帧驱动状态的变化检测/节流引用：避免每帧 setState 触发整页(表格/工具列表)重渲染
  const lastToolSigRef = useRef<string>('')
  const lastToolUpdateRef = useRef<number>(0)
  const lastClassesSigRef = useRef<string>('')
  const lastNamesSigRef = useRef<string>('')
  const lastRegionsSigRef = useRef<string>('')
  // === Jitter buffer 运行时状态(全用 ref，不触发 React 重渲染) ===
  const frameQueueRef = useRef<string[]>([])        // 待播放帧(base64) FIFO 队列
  const playTimerRef = useRef<number | null>(null)   // 播放循环 setTimeout 句柄
  const arrivalEmaRef = useRef<number>(0)            // 帧到达间隔 EMA(ms)，用于匹配播放节奏
  const lastArrivalRef = useRef<number>(0)           // 上一帧到达时刻
  const primedRef = useRef<boolean>(false)           // 缓冲是否已蓄水到目标深度(可开始播放)

  // 摄像头表格列定义
  const cameraColumns: ColumnsType<CameraInfo> = [
    {
      title: '名称',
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
      title: '操作',
      key: 'action',
      render: (_, record) => (
        <Space size="small">
          <Button
            type="link"
            size="small"
            onClick={() => setSelectedCamera(record.id)}
            disabled={record.status !== 'connected'}
          >
            选择
          </Button>
        </Space>
      ),
    },
  ]

  // 加载摄像头列表
  const loadCameras = async () => {
    try {
      const response = await axios.get('/api/camera/list')
      const cameraList = response.data.cameras || []
      setCameras(cameraList)
      // 只在还没有选中摄像头时自动选择第一个已连接的
      const connectedCameras = cameraList.filter((c: CameraInfo) => c.status === 'connected')
      if (connectedCameras.length > 0 && !selectedCamera) {
        setSelectedCamera(connectedCameras[0].id)
      }
    } catch (error) {
      console.error('加载摄像头失败:', error)
    }
  }

  // 加载所有已配置的工具类别
  const loadToolClasses = async () => {
    try {
      const response = await axios.get('/api/tool-detection/tool-classes')
      if (response.data.tool_classes) {
        const classes = response.data.tool_classes.map((t: any) => t.class_name)
        setAllToolClasses(classes)
        const names: Record<string, string> = {}
        response.data.tool_classes.forEach((t: any) => {
          names[t.class_name] = t.class_name_zh
        })
        setToolClassNames(names)
      }
    } catch (error) {
      console.error('加载工具类别失败:', error)
      // 回退到硬编码列表
      setAllToolClasses(Object.keys(toolNames))
    }
  }

  // 连接RTSP摄像头
  const connectRtspCamera = async () => {
    if (!rtspUrl.trim()) {
      message.warning('请输入RTSP地址')
      return
    }
    
    setConnecting(true)
    try {
      const response = await axios.post('/api/camera/connect', {
        rtsp_url: rtspUrl.trim(),
        name: cameraName.trim() || 'RTSP摄像头'
      })
      
      if (response.data.id) {
        message.success(`摄像头连接成功: ${response.data.name}`)
        setRtspUrl('')
        setCameraName('RTSP摄像头')
        await loadCameras()
        setSelectedCamera(response.data.id)
      }
    } catch (error: any) {
      message.error(error.response?.data?.detail || '连接失败，请检查RTSP地址')
    }
    setConnecting(false)
  }

  // 标记工具区域
  const markRegions = async () => {
    if (!selectedCamera) {
      message.warning('请先选择摄像头')
      return
    }
    
    setIsLoading(true)
    try {
      const response = await axios.post('/api/tool-detection/mark', {
        camera_id: selectedCamera
      })
      
      if (response.data.status === 'success') {
        setMarkedRegions(response.data.regions)
        message.success(`已标记 ${response.data.count} 个工具区域`)
      } else if (response.data.status === 'no_tools') {
        message.warning('当前画面未检测到工具，请确保工具在画面中')
      }
    } catch (error: any) {
      message.error(error.response?.data?.detail || '标记失败')
    }
    setIsLoading(false)
  }

  // === Jitter buffer 播放循环：固定节奏从缓冲取帧渲染，缓冲空则保持上一帧(吸收隧道停顿) ===
  const startJitterBuffer = useCallback(() => {
    if (playTimerRef.current != null) return
    const tick = () => {
      const q = frameQueueRef.current
      // 蓄水：未达目标深度前不播放，先建立抗抖动的延迟预算
      if (!primedRef.current) {
        const iv0 = arrivalEmaRef.current || 104
        const target = Math.max(2, Math.min(JITTER_MAX_QUEUE, Math.round(JITTER_TARGET_DELAY_MS / iv0)))
        if (q.length >= target) primedRef.current = true
      }
      if (primedRef.current && q.length > 0) {
        const frame = q.shift()
        if (videoRef.current && frame) {
          videoRef.current.src = `data:image/jpeg;base64,${frame}`
        }
        if (q.length === 0) primedRef.current = false   // 缓冲耗尽 → 下次重新蓄水
      }
      // 播放节奏跟随到达速率(EMA)，钳制在 [MIN,MAX]，使队列稳定在目标深度不drain不creep
      const iv = Math.max(JITTER_MIN_IV, Math.min(JITTER_MAX_IV, arrivalEmaRef.current || 104))
      playTimerRef.current = window.setTimeout(tick, iv)
    }
    playTimerRef.current = window.setTimeout(tick, 30)
  }, [])

  const stopJitterBuffer = useCallback(() => {
    if (playTimerRef.current != null) {
      clearTimeout(playTimerRef.current)
      playTimerRef.current = null
    }
    frameQueueRef.current = []
    primedRef.current = false
    arrivalEmaRef.current = 0
    lastArrivalRef.current = 0
  }, [])

  // 连接WebSocket
  const connectWebSocket = useCallback(() => {
    if (!selectedCamera) return
    
    // 动态获取主机地址 - 和CameraMonitor一致
    const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${wsProtocol}//${window.location.host}/api/tool-detection/stream/${selectedCamera}`
    console.log('[ToolDetection] 连接WebSocket:', wsUrl)
    const ws = new WebSocket(wsUrl)
    
    ws.onopen = () => {
      console.log('[ToolDetection] WebSocket已连接')
      // (重)连接：清空旧缓冲并启动 jitter buffer 播放循环
      frameQueueRef.current = []
      primedRef.current = false
      startJitterBuffer()
      
      // 发送配置
      ws.send(JSON.stringify({
        type: 'config',
        config: {
          confidence: config.confidence / 100,
          scale: config.scale / 10,
          link_mode: config.link_mode,
          timeout_seconds: config.timeout_seconds,
          short_memory_frames: config.short_memory_frames,
          max_memory_frames: config.max_memory_frames,
          width_ratio: config.width_ratio / 10
        }
      }))
    }
    
    ws.onmessage = (event) => {
      try {
        const data: DetectionResult = JSON.parse(event.data)
        
        // 处理帧消息
        if (data.type === 'frame' || data.type === 'tool_detection') {
          // 视频帧不再"到达即渲染"：入 jitter buffer 队列，由播放循环以固定节奏渲染。
          // 实测经 cloudflared 隧道到达间隔 max 1186ms、302 次>300ms 冻结(后端送帧 max 仅163ms)，
          // 冻结诞生在隧道传输段；缓冲+定速播放把"到达抖动"平滑成稳定画面(代价~0.6s延迟)。
          if (data.frame) {
            const now = (typeof performance !== 'undefined' ? performance.now() : Date.now())
            if (lastArrivalRef.current) {
              const dt = now - lastArrivalRef.current
              if (dt > 0 && dt < 2000) {
                arrivalEmaRef.current = arrivalEmaRef.current ? arrivalEmaRef.current * 0.9 + dt * 0.1 : dt
              }
            }
            lastArrivalRef.current = now
            const q = frameQueueRef.current
            q.push(data.frame)
            while (q.length > JITTER_MAX_QUEUE) q.shift()   // 延迟封顶：丢最旧帧
          }
          
          // 工具状态：变化检测 + 8fps 节流，避免每帧 setState 触发整页重渲染导致 UI 卡顿
          if (data.tool_result) {
            const tr = data.tool_result
            const un = tr.unreturned_tools || []
            const to = tr.timeout_tools || []
            const ad = tr.all_detected || []
            const ir = tr.in_region || []
            const sig = [un.join(','), to.join(','), ad.join(','), ir.join(',')].join('|')
            const now = (typeof performance !== 'undefined' ? performance.now() : Date.now())
            if (sig !== lastToolSigRef.current && now - lastToolUpdateRef.current >= 125) {
              lastToolSigRef.current = sig
              lastToolUpdateRef.current = now
              setUnreturnedTools(un)
              setTimeoutTools(to)
              setAllDetected(ad)
              setInRegion(ir)
            }
          }
          
          // 工具类别信息（配置驱动，变化极少）：仅变化时 setState
          if (data.all_tool_classes && data.all_tool_classes.length > 0) {
            const clsSig = data.all_tool_classes.join(',')
            if (clsSig !== lastClassesSigRef.current) {
              lastClassesSigRef.current = clsSig
              setAllToolClasses(data.all_tool_classes)
            }
          }
          if (data.tool_class_names) {
            const nameSig = JSON.stringify(data.tool_class_names)
            if (nameSig !== lastNamesSigRef.current) {
              lastNamesSigRef.current = nameSig
              setToolClassNames(data.tool_class_names)
            }
          }
          if (data.marked_regions) {
            const regSig = data.marked_regions.join(',')
            if (regSig !== lastRegionsSigRef.current) {
              lastRegionsSigRef.current = regSig
              setMarkedRegions(data.marked_regions)
            }
          }
        }
      } catch (e) {
        console.error('[ToolDetection] 解析检测结果失败:', e)
      }
    }
    
    ws.onclose = () => {
      console.log('[ToolDetection] WebSocket已断开')
      // 自动重连
      if (isDetecting) {
        console.log('[ToolDetection] 尝试自动重连...')
        setTimeout(() => {
          if (isDetecting && selectedCamera) {
            connectWebSocket()
          }
        }, 2000)
      }
    }
    
    ws.onerror = (error) => {
      console.error('[ToolDetection] WebSocket错误:', error)
      message.error('WebSocket连接失败')
    }
    
    wsRef.current = ws
  }, [selectedCamera, config])

  // 断开WebSocket
  const disconnectWebSocket = () => {
    stopJitterBuffer()
    if (wsRef.current) {
      wsRef.current.close()
      wsRef.current = null
    }
  }

  // 开始检测
  const startDetection = () => {
    if (!selectedCamera) {
      message.warning('请先选择摄像头')
      return
    }
    
    console.log('[ToolDetection] 开始检测, selectedCamera:', selectedCamera)
    console.log('[ToolDetection] 摄像头列表:', cameras)
    
    connectWebSocket()
    setIsDetecting(true)
  }

  // 停止检测
  const stopDetection = () => {
    disconnectWebSocket()
    setIsDetecting(false)
  }

  // 清除记忆（包括区域配置）
  const clearMemory = async () => {
    if (!selectedCamera) return
    try {
      await axios.post(`/api/tool-detection/clear/${selectedCamera}?mem_type=all`)
      setUnreturnedTools([])
      setTimeoutTools([])
      setMarkedRegions([])
      message.success('已清除记忆和区域')
    } catch (error) {
      message.error('清除失败')
    }
  }

  // 保存配置
  const saveConfig = async () => {
    try {
      await axios.post('/api/tool-detection/config', {
        confidence: config.confidence / 100,
        scale: config.scale / 10,
        link_mode: config.link_mode,
        timeout_seconds: config.timeout_seconds,
        short_memory_frames: config.short_memory_frames,
        max_memory_frames: config.max_memory_frames,
        width_ratio: config.width_ratio / 10
      })
      message.success('配置已保存')
      setConfigVisible(false)
    } catch (error) {
      message.error('保存配置失败')
    }
  }

  // 初始化
  useEffect(() => {
    loadCameras()
    loadToolClasses()
    
    // 加载已保存的区域
    if (selectedCamera) {
      axios.get(`/api/tool-detection/regions/${selectedCamera}`)
        .then(res => {
          if (res.data.regions) {
            setMarkedRegions(Object.keys(res.data.regions))
          }
        })
        .catch(() => {})
    }
  }, [selectedCamera])

  // 清理
  useEffect(() => {
    return () => {
      disconnectWebSocket()
    }
  }, [])

  return (
    <div className="tool-detection">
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
                onClick={connectRtspCamera}
                loading={connecting}
                block
              >
                连接摄像头
              </Button>
            </Space>

            <Table
              columns={cameraColumns}
              dataSource={cameras}
              rowKey="id"
              size="small"
              pagination={false}
              style={{ marginTop: 16 }}
            />
          </Card>

          {/* 工具检测设置 */}
          <Card 
            title={
              <Space>
                <SettingOutlined />
                <span>检测设置</span>
              </Space>
            }
            style={{ marginTop: 16 }}
          >
            <Space direction="vertical" style={{ width: '100%' }}>
              <Button
                type="primary"
                icon={<AimOutlined />}
                onClick={markRegions}
                loading={isLoading}
                disabled={!selectedCamera}
                block
              >
                标记工具区域
              </Button>
              <Button
                icon={<ClearOutlined />}
                onClick={clearMemory}
                disabled={!isDetecting}
                block
              >
                清除记忆
              </Button>
              <Button
                icon={<SettingOutlined />}
                onClick={() => setConfigVisible(true)}
                block
              >
                高级配置
              </Button>
            </Space>
            
            <div style={{ marginTop: 16 }}>
              <Tag color="purple">已标记: {markedRegions.length} 个区域</Tag>
            </div>
          </Card>
        </Col>

        {/* 右侧：视频监控和检测结果 */}
        <Col xs={24} lg={18}>
          <div className="video-wrapper">
            {/* 视频区域 */}
            <Card
              title={
                <Space>
                  <span>工具归位检测</span>
                  {selectedCamera && (
                    <Tag color="blue">{cameras.find(c => c.id === selectedCamera)?.name}</Tag>
                  )}
                </Space>
              }
              extra={
                <Space>
                  {timeoutTools.length > 0 && (
                    <Tag color="error" icon={<AlertOutlined />}>
                      超时: {timeoutTools.map(t => getToolName(t, toolClassNames)).join(', ')}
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
              <div className={`video-container ${timeoutTools.length > 0 ? 'danger' : ''}`}>
                {selectedCamera && isDetecting ? (
                  <img ref={videoRef} alt="视频流" className="video-stream" />
                ) : selectedCamera ? (
                  <div className="no-video">
                    <ToolOutlined style={{ fontSize: 64, color: '#d9d9d9' }} />
                    <p>请点击开始检测</p>
                  </div>
                ) : (
                  <div className="no-video">
                    <VideoCameraOutlined style={{ fontSize: 64, color: '#d9d9d9' }} />
                    <p>请先连接摄像头</p>
                  </div>
                )}
                {timeoutTools.length > 0 && (
                  <div className="danger-overlay">
                    <AlertOutlined className="danger-icon" />
                    <span>超时未归: {timeoutTools.map(t => getToolName(t, toolClassNames)).join(', ')}</span>
                  </div>
                )}
              </div>
            </Card>

            {/* 右侧面板：工具状态 */}
            <div className="right-panel">
              {/* 未归还工具 */}
              <Card
                title="未归还工具"
                className="detection-panel-card"
              >
                <div className="detection-panel">
                  {unreturnedTools.length > 0 ? (
                    <div className="detection-item-list">
                      {unreturnedTools.map((tool, idx) => (
                        <div key={idx} className="detection-item danger">
                          <div className="item-header">
                            <span className="item-name">{getToolIcon(tool)} {getToolName(tool, toolClassNames)}</span>
                            <Tag color="warning">未归位</Tag>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="no-detection">
                      <CheckCircleOutlined style={{ fontSize: 32, color: '#52c41a' }} />
                      <p>所有工具已归位</p>
                    </div>
                  )}
                </div>
              </Card>

              {/* 已归位工具 */}
              <Card
                title="已归位工具"
                className="stats-panel-card"
                style={{ marginTop: 16 }}
              >
                <div className="detection-panel">
                  {inRegion.length > 0 ? (
                    <div className="detection-item-list">
                      {inRegion.map((tool, idx) => (
                        <div key={idx} className="detection-item safe">
                          <div className="item-header">
                            <span className="item-name">{getToolIcon(tool)} {getToolName(tool, toolClassNames)}</span>
                            <Tag color="success">已归位</Tag>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="no-detection">
                      <ToolOutlined style={{ fontSize: 32, color: '#d9d9d9' }} />
                      <p>暂无工具归位</p>
                    </div>
                  )}
                </div>
              </Card>

              {/* 所有工具状态总览 */}
              <Card
                title="工具状态总览"
                className="stats-panel-card"
                style={{ marginTop: 16 }}
              >
                <div className="detection-panel">
                  {allToolClasses.length > 0 ? (
                    <div className="detection-item-list">
                      {allToolClasses.map((cls, idx) => {
                        const isTimeout = timeoutTools.includes(cls)
                        const isUnreturned = unreturnedTools.includes(cls)
                        const isReturned = inRegion.includes(cls)
                        const hasRegion = markedRegions.includes(cls)
                        let statusTag: React.ReactNode
                        if (isTimeout) {
                          statusTag = <Tag color="error">超时</Tag>
                        } else if (isUnreturned) {
                          statusTag = <Tag color="warning">未归位</Tag>
                        } else if (isReturned) {
                          statusTag = <Tag color="success">已归位</Tag>
                        } else if (hasRegion) {
                          statusTag = <Tag color="default">待检测</Tag>
                        } else {
                          statusTag = <Tag color="default">未配置区域</Tag>
                        }
                        return (
                          <div key={idx} className={`detection-item ${isTimeout ? 'danger' : isUnreturned ? 'danger' : isReturned ? 'safe' : ''}`}>
                            <div className="item-header">
                              <span className="item-name">{getToolIcon(cls)} {getToolName(cls, toolClassNames)}</span>
                              {statusTag}
                            </div>
                          </div>
                        )
                      })}
                    </div>
                  ) : (
                    <div className="no-detection">
                      <p>加载中...</p>
                    </div>
                  )}
                </div>
              </Card>

              {/* 当前检测 */}
              <Card
                title="当前检测"
                className="stats-panel-card"
                style={{ marginTop: 16 }}
              >
                <div className="detection-panel">
                  {allDetected.length > 0 ? (
                    <Space wrap>
                      {allDetected.map((tool, idx) => (
                        <Tag 
                          key={idx} 
                          color={inRegion.includes(tool) ? 'green' : 'blue'}
                        >
                          {getToolIcon(tool)} {getToolName(tool, toolClassNames)}
                        </Tag>
                      ))}
                    </Space>
                  ) : (
                    <div className="no-detection">
                      <p>未检测到工具</p>
                    </div>
                  )}
                </div>
              </Card>
            </div>
          </div>
        </Col>
      </Row>

      {/* 配置弹窗 */}
      <Modal
        title="检测配置"
        open={configVisible}
        onOk={saveConfig}
        onCancel={() => setConfigVisible(false)}
      >
        <Form labelCol={{ span: 8 }} wrapperCol={{ span: 16 }}>
          <Form.Item label="置信度阈值">
            <InputNumber
              min={1}
              max={100}
              value={config.confidence}
              onChange={v => setConfig({ ...config, confidence: v || 30 })}
              addonAfter="%"
            />
          </Form.Item>
          <Form.Item label="区域缩放">
            <InputNumber
              min={1}
              max={50}
              value={config.scale}
              onChange={v => setConfig({ ...config, scale: v || 10 })}
              addonAfter="x0.1"
            />
          </Form.Item>
          <Form.Item label="超时时间">
            <InputNumber
              min={5}
              max={300}
              value={config.timeout_seconds}
              onChange={v => setConfig({ ...config, timeout_seconds: v || 15 })}
              addonAfter="秒"
            />
          </Form.Item>
          <Form.Item label="短期记忆帧">
            <InputNumber
              min={1}
              max={50}
              value={config.short_memory_frames}
              onChange={v => setConfig({ ...config, short_memory_frames: v || 5 })}
            />
          </Form.Item>
          <Form.Item label="最大记忆帧">
            <InputNumber
              min={10}
              max={500}
              value={config.max_memory_frames}
              onChange={v => setConfig({ ...config, max_memory_frames: v || 100 })}
            />
          </Form.Item>
          <Divider />
          <p style={{ color: '#666', fontSize: 12 }}>
            提示：短期记忆帧用于过滤短暂遮挡，超时时间用于触发报警
          </p>
        </Form>
      </Modal>
    </div>
  )
}

export default ToolDetection
