import { useState, useEffect } from 'react'
import { Card, Row, Col, Progress, Statistic, Tag, Spin, Descriptions, Divider, Button, Space, message, Tooltip } from 'antd'
import {
  DashboardOutlined,
  DatabaseOutlined,
  WifiOutlined,
  ClockCircleOutlined,
  FireOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  ThunderboltOutlined,
  SettingOutlined,
  ReloadOutlined,
} from '@ant-design/icons'
import './SystemConfig.css'
import {
  AreaChart, Area, XAxis, YAxis, Tooltip as RTooltip, CartesianGrid, ReferenceLine, ResponsiveContainer,
} from 'recharts'

// 内存趋势点(后端 /api/system/memory_trend, 10s/点保留2h)
interface MemoryTrendPoint {
  t: string
  rss_mb: number
  avail_mb: number
  used_mb: number
}

interface MemoryTrend {
  points: MemoryTrendPoint[]
  current_rss_mb: number
  soft_limit_mb: number
  hard_limit_mb: number
}

// 系统信息类型
interface CpuInfo {
  model: string
  cores: number
  usage: number
  frequency_mhz?: number[]
}

interface MemoryInfo {
  total_mb: number
  used_mb: number
  available_mb: number
  usage_percent: number
}

interface DiskInfo {
  filesystem: string
  mount: string
  total_gb: number
  used_gb: number
  available_gb: number
  usage_percent: number
}

interface NetworkInterface {
  name: string
  ip: string
  status: string
}

interface NetworkInfo {
  interfaces: NetworkInterface[]
}

interface UptimeInfo {
  seconds: number
  days: number
  hours: number
  minutes: number
  formatted: string
}

interface OsInfo {
  os?: string
  kernel?: string
  hostname?: string
}

interface NpuInfo {
  available: boolean
  devices: string[]
  cores: number
  load?: number[]
  driver_version?: string
  frequency_mhz?: number
  debug_path_exists?: boolean
  error?: string
}

interface GpuInfo {
  available: boolean
  frequency_mhz: number
  max_frequency_mhz: number
  governor: string
  available_frequencies: number[]
  load_percent: number  // 真实GPU负载
  // Jetson (CUDA/Ampere) 扩展字段
  name?: string
  cuda_cores?: number
  min_frequency_mhz?: number
  available_governors?: string[]
  platform?: string
  error?: string
}

interface InferenceInfo {
  backend: string            // CUDA / CPU / RKNN
  cuda_available: boolean
  active_provider?: string
  providers?: string[]
  onnxruntime_version?: string
  platform?: string
  error?: string
}

interface TemperatureInfo {
  [key: string]: number
}

interface SystemInfo {
  platform?: string          // jetson / rk3588 / unknown
  cpu: CpuInfo
  memory: MemoryInfo
  disk: DiskInfo[]
  temperature: TemperatureInfo
  network: NetworkInfo
  uptime: UptimeInfo
  os: OsInfo
  npu: NpuInfo
  gpu?: GpuInfo
  inference?: InferenceInfo
  cpu_governor?: string
}

const SystemConfig = () => {
  const [loading, setLoading] = useState(true)
  const [systemInfo, setSystemInfo] = useState<SystemInfo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [performanceLoading, setPerformanceLoading] = useState(false)
  const [memoryTrend, setMemoryTrend] = useState<MemoryTrend | null>(null)

  // 获取系统信息
  const fetchSystemInfo = async () => {
    try {
      const response = await fetch('/api/system/info')
      if (!response.ok) throw new Error('获取系统信息失败')
      const data = await response.json()
      setSystemInfo(data)
      setError(null)
    } catch (err: any) {
      setError(err.message || '获取系统信息失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchSystemInfo()
    // 每5秒刷新一次
    const interval = setInterval(fetchSystemInfo, 5000)
    return () => clearInterval(interval)
  }, [])

  // 内存趋势(30s刷新, 后端 10s/点保留2h)
  const fetchMemoryTrend = async () => {
    try {
      const r = await fetch('/api/system/memory_trend')
      if (r.ok) setMemoryTrend(await r.json())
    } catch { /* 趋势图非关键, 静默降级 */ }
  }

  useEffect(() => {
    fetchMemoryTrend()
    const iv = setInterval(fetchMemoryTrend, 30000)
    return () => clearInterval(iv)
  }, [])

  // 格式化内存大小
  const formatMemory = (mb: number) => {
    if (mb >= 1024) {
      return `${(mb / 1024).toFixed(1)} GB`
    }
    return `${mb} MB`
  }

  // 获取温度状态颜色
  const getTempColor = (temp: number) => {
    if (temp < 50) return '#52c41a'
    if (temp < 70) return '#faad14'
    return '#ff4d4f'
  }

  // 渲染CPU信息卡片
  const renderCpuCard = () => (
    <Card 
      title={
        <span>
          <DashboardOutlined style={{ marginRight: 8, color: '#1890ff' }} />
          CPU 状态
        </span>
      }
      className="info-card"
    >
      {systemInfo && (
        <>
          <Descriptions column={1} size="small">
            <Descriptions.Item label="处理器型号">{systemInfo.cpu.model}</Descriptions.Item>
            <Descriptions.Item label="核心数">{systemInfo.cpu.cores} 核</Descriptions.Item>
          </Descriptions>
          <Divider style={{ margin: '12px 0' }} />
          <div className="usage-section">
            <div className="usage-label">CPU 使用率</div>
            <Progress 
              percent={systemInfo.cpu.usage} 
              strokeColor={systemInfo.cpu.usage > 80 ? '#ff4d4f' : '#1890ff'}
              format={(percent) => `${percent}%`}
            />
          </div>
          {systemInfo.cpu.frequency_mhz && systemInfo.cpu.frequency_mhz.length > 0 && (
            <div className="freq-info" style={{ marginTop: 8, color: '#666', fontSize: 12 }}>
              频率: {systemInfo.cpu.frequency_mhz.map((f, i) => (
                <Tag key={i} style={{ marginRight: 4 }}>{f} MHz</Tag>
              ))}
            </div>
          )}
        </>
      )}
    </Card>
  )

  // 渲染内存信息卡片
  const renderMemoryCard = () => (
    <Card 
      title={
        <span>
          <DashboardOutlined style={{ marginRight: 8, color: '#722ed1' }} />
          内存状态
        </span>
      }
      className="info-card"
    >
      {systemInfo && (
        <>
          <Row gutter={16}>
            <Col span={8}>
              <Statistic 
                title="总内存" 
                value={formatMemory(systemInfo.memory.total_mb)}
                valueStyle={{ fontSize: 18 }}
              />
            </Col>
            <Col span={8}>
              <Statistic 
                title="已使用" 
                value={formatMemory(systemInfo.memory.used_mb)}
                valueStyle={{ fontSize: 18, color: '#fa8c16' }}
              />
            </Col>
            <Col span={8}>
              <Statistic 
                title="可用" 
                value={formatMemory(systemInfo.memory.available_mb)}
                valueStyle={{ fontSize: 18, color: '#52c41a' }}
              />
            </Col>
          </Row>
          <Divider style={{ margin: '12px 0' }} />
          <div className="usage-section">
            <div className="usage-label">内存使用率</div>
            <Progress 
              percent={systemInfo.memory.usage_percent} 
              strokeColor={
                systemInfo.memory.usage_percent > 80 ? '#ff4d4f' : 
                systemInfo.memory.usage_percent > 60 ? '#faad14' : '#722ed1'
              }
              format={(percent) => `${percent}%`}
            />
          </div>
          {memoryTrend && memoryTrend.points.length > 2 && (
            <>
              <Divider style={{ margin: '12px 0' }} />
              <div className="usage-label">
                后端内存趋势(2h)
                <span style={{ float: 'right', color: '#999', fontWeight: 400 }}>
                  当前 RSS {memoryTrend.current_rss_mb} MB
                </span>
              </div>
              <ResponsiveContainer width="100%" height={130}>
                <AreaChart data={memoryTrend.points} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                  <XAxis dataKey="t" tick={{ fontSize: 9 }} interval={Math.floor(memoryTrend.points.length / 5)} />
                  <YAxis tick={{ fontSize: 9 }} width={44} />
                  <RTooltip
                    contentStyle={{ fontSize: 11 }}
                    formatter={(v: any, name: any) => [`${v} MB`, name === 'rss_mb' ? '后端RSS' : '系统可用'] as [string, string]}
                  />
                  <Area type="monotone" dataKey="avail_mb" name="avail_mb" stroke="#52c41a" fill="#52c41a" fillOpacity={0.08} strokeWidth={1} dot={false} />
                  <Area type="monotone" dataKey="rss_mb" name="rss_mb" stroke="#722ed1" fill="#722ed1" fillOpacity={0.18} strokeWidth={1.5} dot={false} />
                  <ReferenceLine y={memoryTrend.soft_limit_mb} stroke='#faad14' strokeDasharray='4 4' />
                  <ReferenceLine y={memoryTrend.hard_limit_mb} stroke='#ff4d4f' strokeDasharray='4 4' />
                </AreaChart>
              </ResponsiveContainer>
              <div style={{ fontSize: 11, color: '#999', marginTop: 2 }}>
                黄线=看门狗软线({memoryTrend.soft_limit_mb}MB, 仅告警) 红线=硬线({memoryTrend.hard_limit_mb}MB, 自动重启)
              </div>
            </>
          )}
        </>
      )}
    </Card>
  )

  // 渲染NPU信息卡片
  const renderNpuCard = () => (
    <Card 
      title={
        <span>
          <DashboardOutlined style={{ marginRight: 8, color: '#13c2c2' }} />
          NPU 状态
        </span>
      }
      className="info-card"
    >
      {systemInfo && (
        <div className="npu-section">
          <div className="npu-status">
            {systemInfo.npu.available ? (
              <Tag icon={<CheckCircleOutlined />} color="success">NPU 可用</Tag>
            ) : (
              <Tag icon={<CloseCircleOutlined />} color="error">NPU 不可用</Tag>
            )}
          </div>
          {systemInfo.npu.available && (
            <>
              <Descriptions column={2} size="small" style={{ marginTop: 12 }}>
                <Descriptions.Item label="NPU核心">{systemInfo.npu.cores} 核</Descriptions.Item>
                <Descriptions.Item label="频率">
                  {systemInfo.npu.frequency_mhz || 1000} MHz
                </Descriptions.Item>
              </Descriptions>
              {systemInfo.npu.load && systemInfo.npu.load.length > 0 && (
                <>
                  <Divider style={{ margin: '12px 0' }} />
                  <div className="npu-load">
                    <div className="usage-label">NPU 核心负载</div>
                    {systemInfo.npu.load.map((load, idx) => (
                      <div key={idx} style={{ marginBottom: 4 }}>
                        <span style={{ fontSize: 12, color: '#666' }}>Core {idx}: </span>
                        <Progress 
                          percent={load} 
                          size="small"
                          strokeColor={load > 80 ? '#ff4d4f' : load > 50 ? '#faad14' : '#13c2c2'}
                          format={(p) => `${p}%`}
                          style={{ display: 'inline-block', width: 80 }}
                        />
                      </div>
                    ))}
                  </div>
                </>
              )}
              {systemInfo.npu.driver_version && (
                <div style={{ marginTop: 8, color: '#999', fontSize: 11 }}>
                  驱动: {systemInfo.npu.driver_version}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </Card>
  )

  // 设置性能模式
  const setPerformanceMode = async (mode: string) => {
    setPerformanceLoading(true)
    try {
      const response = await fetch('/api/system/performance', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode })
      })
      if (!response.ok) throw new Error('设置失败')
      const data = await response.json()
      message.success(data.message || `已切换到${mode}模式`)
      fetchSystemInfo()
    } catch (err) {
      message.error('设置性能模式失败')
    } finally {
      setPerformanceLoading(false)
    }
  }

  // 渲染GPU信息卡片
  const renderGpuCard = () => (
    <Card 
      title={
        <span>
          <ThunderboltOutlined style={{ marginRight: 8, color: '#eb2f96' }} />
          GPU 状态
        </span>
      }
      className="info-card"
    >
      {systemInfo && systemInfo.gpu && (
        <div className="gpu-section">
          <div className="gpu-status">
            {systemInfo.gpu.available ? (
              <Tag icon={<CheckCircleOutlined />} color="success">GPU 可用</Tag>
            ) : (
              <Tag icon={<CloseCircleOutlined />} color="error">GPU 不可用</Tag>
            )}
          </div>
          {systemInfo.gpu.available && (
            <>
              {systemInfo.gpu.name && (
                <div style={{ marginBottom: 8, fontSize: 13, fontWeight: 500, color: '#333' }}>
                  {systemInfo.gpu.name}
                  {systemInfo.gpu.cuda_cores ? (
                    <Tag color="purple" style={{ marginLeft: 8 }}>{systemInfo.gpu.cuda_cores} CUDA 核心</Tag>
                  ) : null}
                </div>
              )}
              <Descriptions column={2} size="small" style={{ marginTop: 12 }}>
                <Descriptions.Item label="当前频率">
                  <span style={{ color: '#eb2f96', fontWeight: 'bold' }}>
                    {systemInfo.gpu.frequency_mhz} MHz
                  </span>
                </Descriptions.Item>
                <Descriptions.Item label="最大频率">
                  {systemInfo.gpu.max_frequency_mhz} MHz
                </Descriptions.Item>
                <Descriptions.Item label="调度模式">
                  <Tag color="blue">{systemInfo.gpu.governor}</Tag>
                </Descriptions.Item>
                <Descriptions.Item label="频率范围">
                  {systemInfo.gpu.available_frequencies.length > 0 
                    ? `${systemInfo.gpu.available_frequencies[0]}-${systemInfo.gpu.available_frequencies[systemInfo.gpu.available_frequencies.length-1]} MHz`
                    : '未知'}
                </Descriptions.Item>
              </Descriptions>
              <Divider style={{ margin: '12px 0' }} />
              <div className="gpu-usage">
                <div className="usage-label">GPU 负载</div>
                <Progress 
                  percent={systemInfo.gpu.load_percent || 0} 
                  strokeColor="#eb2f96"
                  format={(percent) => `${percent}%`}
                />
              </div>
              <div className="gpu-freq" style={{ marginTop: 8, color: '#666', fontSize: 12 }}>
                频率: {systemInfo.gpu.frequency_mhz} / {systemInfo.gpu.max_frequency_mhz} MHz
              </div>
            </>
          )}
        </div>
      )}
    </Card>
  )

  // 渲染推理引擎（CUDA 加速）卡片 —— Jetson 平台重点展示
  const renderInferenceCard = () => {
    const inf = systemInfo?.inference
    const isCuda = inf?.backend === 'CUDA' || inf?.cuda_available
    return (
      <Card
        title={
          <span>
            <ThunderboltOutlined style={{ marginRight: 8, color: '#52c41a' }} />
            推理引擎
          </span>
        }
        className="info-card"
      >
        {inf ? (
          <div className="inference-section">
            <div style={{ marginBottom: 8 }}>
              {isCuda ? (
                <Tag icon={<CheckCircleOutlined />} color="success">CUDA GPU 加速已启用</Tag>
              ) : (
                <Tag icon={<CloseCircleOutlined />} color="warning">仅 CPU 推理（未启用 CUDA）</Tag>
              )}
            </div>
            <Descriptions column={1} size="small">
              <Descriptions.Item label="推理后端">
                <Tag color={inf.backend === 'CUDA' ? 'green' : 'orange'}>{inf.backend}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="生效 Provider">
                <span style={{ fontSize: 12 }}>{inf.active_provider || '-'}</span>
              </Descriptions.Item>
              <Descriptions.Item label="ONNXRuntime">
                <span style={{ fontSize: 12 }}>{inf.onnxruntime_version || '-'}</span>
              </Descriptions.Item>
              <Descriptions.Item label="CUDA 可用">
                {inf.cuda_available ? <Tag color="success">是</Tag> : <Tag color="error">否</Tag>}
              </Descriptions.Item>
            </Descriptions>
            {inf.providers && inf.providers.length > 0 && (
              <div style={{ marginTop: 8, fontSize: 11, color: '#999' }}>
                可用 Providers: {inf.providers.join(', ')}
              </div>
            )}
          </div>
        ) : (
          <Tag color="default">加载中…</Tag>
        )}
      </Card>
    )
  }

  // 渲染性能模式配置卡片
  const renderPerformanceCard = () => (
    <Card 
      title={
        <span>
          <SettingOutlined style={{ marginRight: 8, color: '#fa8c16' }} />
          性能模式配置
        </span>
      }
      className="info-card"
      extra={
        <Tooltip title="刷新状态">
          <Button 
            type="text" 
            icon={<ReloadOutlined />} 
            onClick={fetchSystemInfo}
            loading={loading}
          />
        </Tooltip>
      }
    >
      {systemInfo && (
        <div className="performance-section">
          <Row gutter={16}>
            <Col span={12}>
              <Statistic 
                title="CPU 调度模式" 
                value={systemInfo.cpu_governor || 'unknown'}
                valueStyle={{ fontSize: 18 }}
              />
            </Col>
            <Col span={12}>
              <Statistic 
                title="GPU 调度模式" 
                value={systemInfo.gpu?.governor || 'unknown'}
                valueStyle={{ fontSize: 18 }}
              />
            </Col>
          </Row>
          <Divider style={{ margin: '16px 0' }} />
          <div className="performance-buttons">
            <Space wrap>
              <Button 
                type={systemInfo.cpu_governor === 'performance' ? 'primary' : 'default'}
                icon={<ThunderboltOutlined />}
                onClick={() => setPerformanceMode('performance')}
                loading={performanceLoading}
              >
                高性能模式
              </Button>
              <Button 
                type={(systemInfo.cpu_governor === 'ondemand' || systemInfo.cpu_governor === 'schedutil') ? 'primary' : 'default'}
                icon={<DashboardOutlined />}
                onClick={() => setPerformanceMode('ondemand')}
                loading={performanceLoading}
              >
                平衡模式
              </Button>
              <Button 
                type={systemInfo.cpu_governor === 'powersave' ? 'primary' : 'default'}
                icon={<DatabaseOutlined />}
                onClick={() => setPerformanceMode('powersave')}
                loading={performanceLoading}
              >
                节能模式
              </Button>
            </Space>
          </div>
          <div style={{ marginTop: 12, color: '#666', fontSize: 12 }}>
            <p>• 高性能模式：CPU/GPU运行在最高频率，适合实时检测</p>
            <p>• 平衡模式：根据负载自动调整频率，适合日常使用</p>
            <p>• 节能模式：降低频率以减少功耗和发热</p>
          </div>
        </div>
      )}
    </Card>
  )

  // 渲染温度信息卡片
  const renderTemperatureCard = () => (
    <Card 
      title={
        <span>
          <FireOutlined style={{ marginRight: 8, color: '#ff4d4f' }} />
          温度监控
        </span>
      }
      className="info-card"
    >
      {systemInfo && systemInfo.temperature && (
        <div className="temperature-section">
          {Object.entries(systemInfo.temperature).map(([name, temp]) => (
            <div key={name} className="temp-item">
              <div className="temp-name">{name}</div>
              <div className="temp-value" style={{ color: getTempColor(temp) }}>
                {temp}°C
              </div>
              <Progress 
                percent={Math.min(temp / 100 * 100, 100)} 
                showInfo={false}
                strokeColor={getTempColor(temp)}
                trailColor="#f0f0f0"
              />
            </div>
          ))}
          {Object.keys(systemInfo.temperature).length === 0 && (
            <div style={{ color: '#999', textAlign: 'center' }}>暂无温度数据</div>
          )}
        </div>
      )}
    </Card>
  )

  // 渲染磁盘信息卡片
  const renderDiskCard = () => (
    <Card 
      title={
        <span>
          <DatabaseOutlined style={{ marginRight: 8, color: '#fa8c16' }} />
          磁盘状态
        </span>
      }
      className="info-card"
    >
      {systemInfo && systemInfo.disk && (
        <div className="disk-section">
          {systemInfo.disk.map((disk, index) => (
            <div key={index} className="disk-item">
              <div className="disk-header">
                <span className="disk-mount">{disk.mount}</span>
                <span className="disk-size">
                  {disk.available_gb.toFixed(1)}GB / {disk.total_gb.toFixed(1)}GB 可用
                </span>
              </div>
              <Progress 
                percent={disk.usage_percent} 
                strokeColor={disk.usage_percent > 80 ? '#ff4d4f' : '#fa8c16'}
                format={(percent) => `已用 ${percent}%`}
              />
            </div>
          ))}
          {systemInfo.disk.length === 0 && (
            <div style={{ color: '#999', textAlign: 'center' }}>暂无磁盘数据</div>
          )}
        </div>
      )}
    </Card>
  )

  // 渲染网络信息卡片
  const renderNetworkCard = () => (
    <Card 
      title={
        <span>
          <WifiOutlined style={{ marginRight: 8, color: '#52c41a' }} />
          网络状态
        </span>
      }
      className="info-card"
    >
      {systemInfo && systemInfo.network && (
        <div className="network-section">
          {systemInfo.network.interfaces.map((iface, index) => (
            <div key={index} className="network-item">
              <div className="network-name">
                <Tag color={iface.status === 'UP' ? 'success' : 'default'}>
                  {iface.name}
                </Tag>
              </div>
              <div className="network-ip">{iface.ip}</div>
            </div>
          ))}
          {systemInfo.network.interfaces.length === 0 && (
            <div style={{ color: '#999', textAlign: 'center' }}>暂无网络接口</div>
          )}
        </div>
      )}
    </Card>
  )

  // 渲染系统信息卡片
  const renderSystemCard = () => (
    <Card 
      title={
        <span>
          <ClockCircleOutlined style={{ marginRight: 8, color: '#eb2f96' }} />
          系统信息
        </span>
      }
      className="info-card"
    >
      {systemInfo && (
        <>
          <Descriptions column={1} size="small">
            <Descriptions.Item label="操作系统">{systemInfo.os.os || 'Linux'}</Descriptions.Item>
            <Descriptions.Item label="内核版本">{systemInfo.os.kernel || '-'}</Descriptions.Item>
            <Descriptions.Item label="主机名">{systemInfo.os.hostname || '-'}</Descriptions.Item>
          </Descriptions>
          <Divider style={{ margin: '12px 0' }} />
          <div className="uptime-section">
            <div className="uptime-label">系统运行时间</div>
            <div className="uptime-value">{systemInfo.uptime.formatted}</div>
          </div>
        </>
      )}
    </Card>
  )

  if (loading) {
    return (
      <div className="system-config-page loading-page">
        <Spin size="large" tip="加载系统信息..." />
      </div>
    )
  }

  if (error) {
    return (
      <div className="system-config-page error-page">
        <Card>
          <div style={{ textAlign: 'center', padding: 40 }}>
            <CloseCircleOutlined style={{ fontSize: 48, color: '#ff4d4f' }} />
            <p style={{ marginTop: 16, color: '#ff4d4f' }}>{error}</p>
            <a onClick={fetchSystemInfo}>点击重试</a>
          </div>
        </Card>
      </div>
    )
  }

  return (
    <div className="system-config-page">
      <div className="system-info-grid">
        <Row gutter={[16, 16]}>
          {/* 第一行：CPU、内存、[NPU(RK) 或 推理引擎(Jetson)]、GPU */}
          <Col xs={24} lg={6}>
            {renderCpuCard()}
          </Col>
          <Col xs={24} lg={6}>
            {renderMemoryCard()}
          </Col>
          <Col xs={24} lg={6}>
            {systemInfo?.platform === 'jetson' ? renderInferenceCard() : renderNpuCard()}
          </Col>
          <Col xs={24} lg={6}>
            {renderGpuCard()}
          </Col>
          
          {/* 第二行：性能模式配置 */}
          <Col xs={24} lg={24}>
            {renderPerformanceCard()}
          </Col>
          
          {/* 第三行：温度、磁盘、网络 */}
          <Col xs={24} lg={8}>
            {renderTemperatureCard()}
          </Col>
          <Col xs={24} lg={8}>
            {renderDiskCard()}
          </Col>
          <Col xs={24} lg={8}>
            {renderNetworkCard()}
          </Col>
          
          {/* 第四行：系统信息 */}
          <Col xs={24} lg={24}>
            {renderSystemCard()}
          </Col>
        </Row>
      </div>
    </div>
  )
}

export default SystemConfig
