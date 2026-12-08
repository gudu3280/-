import { useState, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { Card, Row, Col, Skeleton } from 'antd'
import {
  SettingOutlined,
  TeamOutlined,
  DesktopOutlined,
  ApiOutlined,
  VideoCameraOutlined,
  AlertOutlined,
} from '@ant-design/icons'
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts'
import './Home.css'

// 获取当前日期
const getCurrentDate = () => {
  const now = new Date()
  const year = now.getFullYear()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${year} - ${month} - ${day}`
}

// 获取问候语
const getGreeting = () => {
  const hour = new Date().getHours()
  if (hour < 6) return '夜深了，注意休息'
  if (hour < 9) return '早上好，新的一天开始了'
  if (hour < 12) return '上午好，工作顺利'
  if (hour < 14) return '中午好，记得休息'
  if (hour < 18) return '下午好，继续加油'
  return '晚上好，夜间守护更安心'
}

interface Statistics {
  total_persons: number
  online_devices: number
  total_devices: number
  offline_devices: number
  alarm_count: number
}

interface DetectionStats {
  total: number
  danger: number
  safe: number
  categories: Record<string, number>
}

// 动画数字计数器 Hook
const useAnimatedNumber = (target: number, duration = 600) => {
  const [current, setCurrent] = useState(0)
  const prevRef = useRef(0)
  const animRef = useRef<number>(0)

  useEffect(() => {
    const start = prevRef.current
    const diff = target - start
    if (diff === 0) return

    const startTime = performance.now()
    const animate = (time: number) => {
      const elapsed = time - startTime
      const progress = Math.min(elapsed / duration, 1)
      // easeOutExpo
      const eased = progress === 1 ? 1 : 1 - Math.pow(2, -10 * progress)
      setCurrent(Math.round(start + diff * eased))
      if (progress < 1) {
        animRef.current = requestAnimationFrame(animate)
      } else {
        prevRef.current = target
      }
    }
    animRef.current = requestAnimationFrame(animate)
    return () => cancelAnimationFrame(animRef.current)
  }, [target, duration])

  return current
}

// 动画计数器组件
const AnimatedCounter = ({ value, color, prefix, title }: {
  value: number; color: string; prefix: React.ReactNode; title: string
}) => {
  const display = useAnimatedNumber(value)
  return (
    <div className="animated-stat">
      <div className="stat-icon">{prefix}</div>
      <div className="stat-info">
        <span className="stat-title-text">{title}</span>
        <span className="stat-number" style={{ color }}>{display}</span>
      </div>
    </div>
  )
}

// 类别名称映射
const categoryLabels: Record<string, string> = {
  flame: '火焰', flipflop: '拖鞋', safetyhelmet: '安全帽',
  multimeter: '万用表', longnosepliers: '尖嘴钳', screwdriver: '螺丝刀',
  wirestripper: '剥线钳', fallen: '跌倒', smoking: '吸烟',
}

const DANGER_COLORS = ['#ff4d4f', '#ff7a45', '#faad14']
const SAFE_COLORS = ['#1890ff', '#36cfc9', '#9254de', '#52c41a', '#eb2f96']

const Home = () => {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(true)
  const [statistics, setStatistics] = useState<Statistics>({
    total_persons: 1, online_devices: 0, total_devices: 0, offline_devices: 0, alarm_count: 0,
  })
  const [detectionStats, setDetectionStats] = useState<DetectionStats>({
    total: 0, danger: 0, safe: 0, categories: {},
  })

  useEffect(() => {
    Promise.all([
      fetch('/api/statistics').then(r => r.json()).catch(() => null),
      fetch('/api/statistics/total').then(r => r.json()).catch(() => null),
    ]).then(([sys, det]) => {
      if (sys) setStatistics(sys)
      if (det) setDetectionStats(det)
      setLoading(false)
    })
    // 定时刷新
    const timer = setInterval(() => {
      fetch('/api/statistics').then(r => r.json()).then(setStatistics).catch(() => {})
      fetch('/api/statistics/total').then(r => r.json()).then(setDetectionStats).catch(() => {})
    }, 5000)
    return () => clearInterval(timer)
  }, [])

  // 构建环形图数据
  const chartData = Object.entries(detectionStats.categories).map(([key, count]) => ({
    name: categoryLabels[key] || key,
    value: count,
    isDanger: ['flame', 'fallen', 'smoking'].includes(key),
  }))

  const getChartColor = (entry: { isDanger: boolean }, index: number) => {
    return entry.isDanger ? DANGER_COLORS[index % DANGER_COLORS.length] : SAFE_COLORS[index % SAFE_COLORS.length]
  }

  // 所有 hook 必须在 early return 之前调用
  const animTotal = useAnimatedNumber(detectionStats.total)
  const animDanger = useAnimatedNumber(detectionStats.danger)
  const animSafe = useAnimatedNumber(detectionStats.safe)

  if (loading) {
    return (
      <div className="home-page">
        <Card className="banner-card" bordered={false}>
          <Skeleton active paragraph={{ rows: 2 }} />
        </Card>
        <Card className="stats-card" bordered={false}>
          <Skeleton active paragraph={{ rows: 1 }} />
        </Card>
        <Row gutter={16}>
          <Col span={12}><Card bordered={false}><Skeleton active /></Card></Col>
          <Col span={12}><Card bordered={false}><Skeleton active /></Card></Col>
        </Row>
      </div>
    )
  }

  return (
    <div className="home-page">
      {/* 顶部横幅 */}
      <Card className="banner-card" bordered={false}>
        <div className="banner-content">
          <div className="banner-left">
            <div className="date-box">{getCurrentDate()}</div>
            <div className="greeting">{getGreeting()}</div>
          </div>
          <div className="banner-right">
            <div className="live-badge">
              <span className="live-dot" />
              <span>系统运行中</span>
            </div>
          </div>
        </div>
        <div className="banner-illustration"><div className="city-bg" /></div>
      </Card>

      {/* 统计数据卡片 */}
      <Card className="stats-card" bordered={false}>
        <Row gutter={24}>
          <Col xs={12} sm={6}>
            <AnimatedCounter
              title="人员总数"
              value={statistics.total_persons}
              color="#722ed1"
              prefix={<TeamOutlined style={{ fontSize: 24 }} />}
            />
          </Col>
          <Col xs={12} sm={6}>
            <AnimatedCounter
              title="在线设备数"
              value={statistics.online_devices}
              color="#52c41a"
              prefix={<DesktopOutlined style={{ fontSize: 24 }} />}
            />
          </Col>
          <Col xs={12} sm={6}>
            <AnimatedCounter
              title="设备总数"
              value={statistics.total_devices}
              color="#1890ff"
              prefix={<ApiOutlined style={{ fontSize: 24 }} />}
            />
          </Col>
          <Col xs={12} sm={6}>
            <AnimatedCounter
              title="离线设备数"
              value={statistics.offline_devices}
              color={statistics.offline_devices > 0 ? '#ff4d4f' : '#52c41a'}
              prefix={<DesktopOutlined style={{ fontSize: 24 }} />}
            />
          </Col>
        </Row>
      </Card>

      {/* 快捷入口 */}
      <Card className="base-manage-card" bordered={false}>
        <div className="section-title">
          <span className="title-indicator" />
          快捷入口
        </div>
        <div className="manage-grid">
          <div className="manage-item" onClick={() => navigate('/camera')}>
            <div className="manage-icon" style={{ background: 'linear-gradient(135deg, #e6f7ff 0%, #bae7ff 100%)' }}>
              <VideoCameraOutlined style={{ color: '#1890ff', fontSize: 22 }} />
            </div>
            <span className="manage-label">摄像头监控</span>
          </div>
          <div className="manage-item" onClick={() => navigate('/alarm')}>
            <div className="manage-icon" style={{ background: 'linear-gradient(135deg, #fff1f0 0%, #ffccc7 100%)' }}>
              <AlertOutlined style={{ color: '#ff4d4f', fontSize: 22 }} />
            </div>
            <span className="manage-label">报警管理</span>
          </div>
          <div className="manage-item" onClick={() => navigate('/message')}>
            <div className="manage-icon" style={{ background: 'linear-gradient(135deg, #e6fffb 0%, #b5f5ec 100%)' }}>
              <AlertOutlined style={{ color: '#13c2c2', fontSize: 22 }} />
            </div>
            <span className="manage-label">消息中心</span>
          </div>
          <div className="manage-item" onClick={() => navigate('/system')}>
            <div className="manage-icon" style={{ background: 'linear-gradient(135deg, #f9f0ff 0%, #d3adf7 100%)' }}>
              <SettingOutlined style={{ color: '#722ed1', fontSize: 22 }} />
            </div>
            <span className="manage-label">系统配置</span>
          </div>
        </div>
      </Card>

      {/* 检测统计 + 报警统计 */}
      <Row gutter={16}>
        <Col xs={24} span={chartData.length > 0 ? 14 : 24}>
          <Card className="alarm-stats-card" bordered={false}>
            <div className="section-title">
              <span className="title-indicator" />
              检测统计
            </div>
            <Row gutter={24} align="middle">
              <Col xs={24} sm={12}>
                <div className="alarm-stat-row">
                  <span className="alarm-stat-label">今日报警次数</span>
                  <span className={`alarm-stat-value ${statistics.alarm_count > 0 ? 'danger' : 'safe'}`}>
                    {statistics.alarm_count}
                  </span>
                </div>
                <div className="alarm-stat-row" style={{ marginTop: 16 }}>
                  <span className="alarm-stat-label">系统状态</span>
                  <span className="system-status">
                    <span className="status-pulse" />
                    正常运行
                  </span>
                </div>
              </Col>
              <Col xs={24} sm={12}>
                <div className="detection-summary">
                  <div className="summary-item">
                    <span className="summary-num total">{animTotal}</span>
                    <span className="summary-label">累计检测</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-num danger">{animDanger}</span>
                    <span className="summary-label">危险检测</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-num safe">{animSafe}</span>
                    <span className="summary-label">安全检测</span>
                  </div>
                </div>
              </Col>
            </Row>
          </Card>
        </Col>
        {chartData.length > 0 && (
          <Col xs={24} span={10}>
            <Card className="chart-card" bordered={false}>
              <div className="section-title">
                <span className="title-indicator" />
                类别分布
              </div>
              <div className="chart-container">
                <ResponsiveContainer width="100%" height={180}>
                  <PieChart>
                    <Pie
                      data={chartData}
                      cx="50%"
                      cy="50%"
                      innerRadius={45}
                      outerRadius={70}
                      paddingAngle={3}
                      dataKey="value"
                      animationBegin={0}
                      animationDuration={800}
                    >
                      {chartData.map((entry, index) => (
                        <Cell key={index} fill={getChartColor(entry, index)} stroke="none" />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(value, name) => [`${value} 次`, name]}
                      contentStyle={{ borderRadius: 8, border: 'none', boxShadow: '0 4px 12px rgba(0,0,0,0.1)' }}
                    />
                  </PieChart>
                </ResponsiveContainer>
                <div className="chart-legend">
                  {chartData.map((item, idx) => (
                    <div key={idx} className="legend-item">
                      <span className="legend-dot" style={{ background: getChartColor(item, idx) }} />
                      <span className="legend-name">{item.name}</span>
                      <span className="legend-value">{item.value}</span>
                    </div>
                  ))}
                </div>
              </div>
            </Card>
          </Col>
        )}
      </Row>
    </div>
  )
}

export default Home
