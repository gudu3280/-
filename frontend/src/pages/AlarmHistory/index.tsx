import { useState, useEffect, useMemo } from 'react'
import { Card, Table, Tag, Button, Space, Select, message, Badge, Modal, Descriptions } from 'antd'
import {
  AlertOutlined,
  DeleteOutlined,
  ReloadOutlined,
  ExclamationCircleOutlined,
  WarningOutlined,
  InfoCircleOutlined,
} from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import { BarChart, Bar, XAxis, YAxis, ResponsiveContainer, Tooltip as ReTooltip, Cell } from 'recharts'
import dayjs from 'dayjs'
import './AlarmHistory.css'



interface AlarmRecord {
  id: string
  timestamp: string
  class_name: string
  class_name_zh: string
  confidence: number
  alarm_level: 'high' | 'medium' | 'low'
  camera_id: string
  image_path: string | null
}

interface AlarmHistoryResponse {
  total: number
  records: AlarmRecord[]
}

// 报警级别配置
const levelConfig = {
  high: { color: 'error', icon: <ExclamationCircleOutlined />, text: '高级' },
  medium: { color: 'warning', icon: <WarningOutlined />, text: '中级' },
  low: { color: 'info', icon: <InfoCircleOutlined />, text: '低级' },
}

// 危险类别配置
const dangerClassConfig: Record<string, { color: string; label: string }> = {
  flame: { color: 'error', label: '火焰' },
  fallen: { color: 'error', label: '跌倒' },
  smoking: { color: 'warning', label: '吸烟' },
}

const AlarmHistory = () => {
  const [loading, setLoading] = useState(false)
  const [alarmHistory, setAlarmHistory] = useState<AlarmHistoryResponse>({
    total: 0,
    records: [],
  })
  const [selectedLevel, setSelectedLevel] = useState<string | undefined>()
  const [selectedClass, setSelectedClass] = useState<string | undefined>()
  const [selectedAlarm, setSelectedAlarm] = useState<AlarmRecord | null>(null)
  const [detailVisible, setDetailVisible] = useState(false)

  // 获取报警历史
  const fetchAlarmHistory = async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      params.append('limit', '100')
      if (selectedLevel) params.append('level', selectedLevel)
      if (selectedClass) params.append('class_name', selectedClass)

      const res = await fetch(`/api/alarm/history?${params.toString()}`)
      const data = await res.json()
      setAlarmHistory(data)
    } catch (error) {
      message.error('获取报警历史失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchAlarmHistory()
  }, [selectedLevel, selectedClass])

  // 清空报警历史
  const handleClearHistory = () => {
    Modal.confirm({
      title: '确认清空',
      icon: <ExclamationCircleOutlined />,
      content: '确定要清空所有报警历史吗？此操作不可恢复。',
      okText: '确认',
      cancelText: '取消',
      onOk: async () => {
        try {
          const res = await fetch('/api/alarm/history', { method: 'DELETE' })
          if (res.ok) {
            message.success('已清空报警历史')
            fetchAlarmHistory()
          }
        } catch (error) {
          message.error('清空失败')
        }
      },
    })
  }

  // 查看详情
  const showDetail = (record: AlarmRecord) => {
    setSelectedAlarm(record)
    setDetailVisible(true)
  }

  // 表格列定义
  const columns: ColumnsType<AlarmRecord> = [
    {
      title: '时间',
      dataIndex: 'timestamp',
      key: 'timestamp',
      width: 180,
      render: (timestamp: string) => dayjs(timestamp).format('YYYY-MM-DD HH:mm:ss'),
    },
    {
      title: '报警类型',
      dataIndex: 'class_name_zh',
      key: 'class_name_zh',
      width: 120,
      render: (text: string, record) => {
        const config = dangerClassConfig[record.class_name] || { color: 'default', label: text }
        return (
          <Tag color={config.color} icon={<AlertOutlined />}>
            {text}
          </Tag>
        )
      },
    },
    {
      title: '报警级别',
      dataIndex: 'alarm_level',
      key: 'alarm_level',
      width: 100,
      render: (level: 'high' | 'medium' | 'low') => {
        const config = levelConfig[level]
        return (
          <Tag color={config.color} icon={config.icon}>
            {config.text}
          </Tag>
        )
      },
    },
    {
      title: '置信度',
      dataIndex: 'confidence',
      key: 'confidence',
      width: 100,
      render: (confidence: number) => `${(confidence * 100).toFixed(1)}%`,
    },
    {
      title: '摄像头ID',
      dataIndex: 'camera_id',
      key: 'camera_id',
      width: 100,
    },
    {
      title: '操作',
      key: 'action',
      width: 100,
      render: (_, record) => (
        <Button type="link" onClick={() => showDetail(record)}>
          详情
        </Button>
      ),
    },
  ]

  // 按小时统计报警频率
  const hourlyData = useMemo(() => {
    const counts: Record<number, number> = {}
    for (let i = 0; i < 24; i++) counts[i] = 0
    alarmHistory.records.forEach(r => {
      const h = new Date(r.timestamp).getHours()
      counts[h] = (counts[h] || 0) + 1
    })
    return Object.entries(counts).map(([h, c]) => ({
      hour: `${h}时`,
      count: c,
      hasData: c > 0,
    }))
  }, [alarmHistory.records])

  return (
    <div className="alarm-history">
      {/* 报警频率图表 */}
      {alarmHistory.total > 0 && (
        <Card className="alarm-chart-card" bordered={false} style={{ marginBottom: 16 }}>
          <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 12, display: 'flex', alignItems: 'center', gap: 8 }}>
            <AlertOutlined style={{ color: '#ff4d4f' }} />
            <span>报警频率分布（按小时）</span>
          </div>
          <ResponsiveContainer width="100%" height={120}>
            <BarChart data={hourlyData} margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
              <XAxis dataKey="hour" tick={{ fontSize: 10 }} axisLine={false} tickLine={false} />
              <YAxis hide allowDecimals={false} />
              <ReTooltip
                formatter={(value) => [`${value} 次`, '报警数']}
                contentStyle={{ borderRadius: 8, border: 'none', boxShadow: '0 2px 8px rgba(0,0,0,0.12)', fontSize: 12 }}
              />
              <Bar dataKey="count" radius={[3, 3, 0, 0]} animationDuration={600}>
                {hourlyData.map((entry, idx) => (
                  <Cell key={idx} fill={entry.count > 5 ? '#ff4d4f' : entry.count > 0 ? '#faad14' : '#f0f0f0'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>
      )}
      <Card
        title={
          <Space>
            <AlertOutlined />
            <span>报警历史</span>
            <Badge count={alarmHistory.total} style={{ backgroundColor: '#ff4d4f' }} />
          </Space>
        }
        extra={
          <Space>
            <Select
              placeholder="报警级别"
              style={{ width: 120 }}
              allowClear
              value={selectedLevel}
              onChange={setSelectedLevel}
              options={[
                { value: 'high', label: '高级' },
                { value: 'medium', label: '中级' },
                { value: 'low', label: '低级' },
              ]}
            />
            <Select
              placeholder="报警类型"
              style={{ width: 120 }}
              allowClear
              value={selectedClass}
              onChange={setSelectedClass}
              options={[
                { value: 'flame', label: '火焰' },
                { value: 'fallen', label: '跌倒' },
                { value: 'smoking', label: '吸烟' },
              ]}
            />
            <Button icon={<ReloadOutlined />} onClick={fetchAlarmHistory}>
              刷新
            </Button>
            <Button danger icon={<DeleteOutlined />} onClick={handleClearHistory}>
              清空历史
            </Button>
          </Space>
        }
      >
        <Table
          columns={columns}
          dataSource={alarmHistory.records}
          rowKey="id"
          loading={loading}
          pagination={{
            pageSize: 20,
            showSizeChanger: true,
            showTotal: (total) => `共 ${total} 条记录`,
          }}
        />
      </Card>

      {/* 详情弹窗 */}
      <Modal
        title="报警详情"
        open={detailVisible}
        onCancel={() => setDetailVisible(false)}
        footer={null}
        width={600}
      >
        {selectedAlarm && (
          <Descriptions column={2} bordered>
            <Descriptions.Item label="报警ID">{selectedAlarm.id}</Descriptions.Item>
            <Descriptions.Item label="报警时间">
              {dayjs(selectedAlarm.timestamp).format('YYYY-MM-DD HH:mm:ss')}
            </Descriptions.Item>
            <Descriptions.Item label="报警类型">
              <Tag color={dangerClassConfig[selectedAlarm.class_name]?.color || 'default'}>
                {selectedAlarm.class_name_zh}
              </Tag>
            </Descriptions.Item>
            <Descriptions.Item label="报警级别">
              <Tag color={levelConfig[selectedAlarm.alarm_level].color}>
                {levelConfig[selectedAlarm.alarm_level].text}
              </Tag>
            </Descriptions.Item>
            <Descriptions.Item label="置信度">
              {(selectedAlarm.confidence * 100).toFixed(1)}%
            </Descriptions.Item>
            <Descriptions.Item label="摄像头ID">{selectedAlarm.camera_id}</Descriptions.Item>
          </Descriptions>
        )}
      </Modal>
    </div>
  )
}

export default AlarmHistory
