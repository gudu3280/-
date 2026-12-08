import { useState, useEffect } from 'react'
import { Card, Table, Select, Input, Button, Tag, Space, DatePicker, Menu, Empty, Row, Col, Spin, message, Popconfirm, Descriptions, Badge } from 'antd'
import {
  MessageOutlined,
  SearchOutlined,
  ReloadOutlined,
  VideoCameraOutlined,
  ClockCircleOutlined,
  CheckCircleOutlined,
  ExclamationCircleOutlined,
} from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import dayjs from 'dayjs'
import axios from 'axios'
import './MessageCenter.css'

const { RangePicker } = DatePicker

// 报警记录类型（与后端对应）
interface AlarmRecord {
  id: string
  timestamp: string
  class_name: string
  class_name_zh: string
  confidence: number
  alarm_level: 'low' | 'medium' | 'high'
  camera_id: string
  image_path: string | null
  processed?: boolean
}

// 报警历史响应
interface AlarmHistoryResponse {
  total: number
  records: AlarmRecord[]
}

// 消息级别颜色映射
const levelColors: Record<string, string> = {
  'low': 'default',
  'medium': 'warning',
  'high': 'error',
}

// 级别中文映射
const levelNames: Record<string, string> = {
  'low': '普通',
  'medium': '重要',
  'high': '紧急',
}

// 消息类型映射
const messageTypeNames: Record<string, string> = {
  'multimeter': '万用表',
  'longnosepliers': '尖嘴钳',
  'screwdriver': '螺丝刀',
  'wirestripper': '剥线钳',
  'flame': '火焰',
  'smoking': '吸烟',
  'fallen': '跌倒',
  'safetyhelmet': '安全帽',
}

const MessageCenter = () => {
  const [activeTab, setActiveTab] = useState('realtime')
  const [messageLevel, setMessageLevel] = useState<string>()
  const [processStatus, setProcessStatus] = useState<string>('全部')
  const [searchText, setSearchText] = useState('')
  const [selectedRowKeys, setSelectedRowKeys] = useState<React.Key[]>([])
  
  // 真实数据状态
  const [loading, setLoading] = useState(false)
  const [alarmRecords, setAlarmRecords] = useState<AlarmRecord[]>([])
  const [selectedAlarm, setSelectedAlarm] = useState<AlarmRecord | null>(null)
  const [processedIds, setProcessedIds] = useState<Set<string>>(new Set())

  // 获取报警历史
  const fetchAlarmHistory = async () => {
    setLoading(true)
    try {
      const params: any = { limit: 50 }
      if (messageLevel) {
        params.level = messageLevel
      }
      
      const response = await axios.get<AlarmHistoryResponse>('/api/alarm/history', { params })
      setAlarmRecords(response.data.records || [])
    } catch (error) {
      console.error('获取报警历史失败:', error)
    }
    setLoading(false)
  }

  // 初始加载
  useEffect(() => {
    if (activeTab === 'realtime') {
      fetchAlarmHistory()
    }
  }, [activeTab, messageLevel])

  // 自动刷新（每10秒）
  useEffect(() => {
    if (activeTab !== 'realtime') return
    
    const interval = setInterval(() => {
      fetchAlarmHistory()
    }, 10000)
    
    return () => clearInterval(interval)
  }, [activeTab, messageLevel])

  // 标记为已处理
  const markAsProcessed = (id: string) => {
    setProcessedIds(prev => new Set([...prev, id]))
    message.success('已标记为已处理')
  }

  // 批量标记为已处理
  const batchMarkAsProcessed = () => {
    if (selectedRowKeys.length === 0) {
      message.warning('请先选择要处理的消息')
      return
    }
    setProcessedIds(prev => new Set([...prev, ...selectedRowKeys.map(k => String(k))]))
    setSelectedRowKeys([])
    message.success(`已批量处理 ${selectedRowKeys.length} 条消息`)
  }

  // 删除消息
  const deleteMessage = (id: string) => {
    setAlarmRecords(prev => prev.filter(r => r.id !== id))
    if (selectedAlarm?.id === id) {
      setSelectedAlarm(null)
    }
    message.success('已删除消息')
  }

  // 清空所有消息
  const clearAllMessages = async () => {
    try {
      await axios.delete('/api/alarm/history')
      setAlarmRecords([])
      setProcessedIds(new Set())
      setSelectedAlarm(null)
      message.success('已清空所有消息')
    } catch (error) {
      message.error('清空失败')
    }
  }

  // 过滤后的数据
  const filteredRecords = alarmRecords.filter(record => {
    if (processStatus === '已处理') {
      return processedIds.has(record.id)
    } else if (processStatus === '未处理') {
      return !processedIds.has(record.id)
    }
    return true
  }).filter(record => {
    if (searchText) {
      return record.class_name_zh?.includes(searchText) || 
             record.camera_id?.includes(searchText)
    }
    return true
  })

  // 判断是否为工具归位检测（这些没有真实置信度）
  const isToolDetection = (className: string) => {
    return ['multimeter', 'longnosepliers', 'screwdriver', 'wirestripper'].includes(className)
  }

  // 实时消息表格列定义
  const messageColumns: ColumnsType<AlarmRecord> = [
    { 
      title: '序号', 
      key: 'index',
      width: 60, 
      align: 'center',
      render: (_, __, index) => index + 1
    },
    { 
      title: '消息源', 
      dataIndex: 'camera_id', 
      width: 140,
      render: (camera_id) => (
        <Space>
          <VideoCameraOutlined />
          <span>摄像头 {camera_id?.slice(0, 6) || '未知'}</span>
        </Space>
      )
    },
    { 
      title: '消息类型', 
      dataIndex: 'class_name', 
      width: 120,
      render: (className, record) => (
        <Tag color="blue">
          {record.class_name_zh || messageTypeNames[className] || className}
        </Tag>
      )
    },
    { 
      title: '消息级别', 
      dataIndex: 'alarm_level', 
      width: 100,
      render: (level: string) => (
        <Tag color={levelColors[level]}>
          {levelNames[level] || level}
        </Tag>
      )
    },
    { 
      title: '消息时间', 
      dataIndex: 'timestamp', 
      width: 170,
      render: (time: string) => (
        <Space>
          <ClockCircleOutlined style={{ color: '#999' }} />
          <span>{dayjs(time).format('MM-DD HH:mm:ss')}</span>
        </Space>
      )
    },
    { 
      title: '智能消息', 
      key: 'smart',
      ellipsis: true,
      render: (_, record) => {
        const typeName = record.class_name_zh || messageTypeNames[record.class_name] || record.class_name
        // 工具归位检测不显示置信度（因为没有真实检测数据）
        if (isToolDetection(record.class_name)) {
          return `检测到${typeName}超时未归位`
        }
        // 其他检测显示置信度
        return `检测到${typeName}`
      }
    },
    { 
      title: '处理状态', 
      key: 'status', 
      width: 100,
      render: (_, record) => (
        processedIds.has(record.id) ? (
          <Tag color="success" icon={<CheckCircleOutlined />}>已处理</Tag>
        ) : (
          <Tag color="warning" icon={<ExclamationCircleOutlined />}>未处理</Tag>
        )
      )
    },
    {
      title: '操作',
      key: 'action',
      width: 150,
      render: (_, record) => (
        <Space size="small">
          <Button type="link" size="small" onClick={() => setSelectedAlarm(record)}>
            详情
          </Button>
          {!processedIds.has(record.id) && (
            <Button type="link" size="small" onClick={() => markAsProcessed(record.id)}>
              处理
            </Button>
          )}
          <Popconfirm
            title="确定删除此消息？"
            onConfirm={() => deleteMessage(record.id)}
            okText="确定"
            cancelText="取消"
          >
            <Button type="link" size="small" danger>
              删除
            </Button>
          </Popconfirm>
        </Space>
      )
    },
  ]

  // 左侧菜单项
  const sideMenuItems = [
    { key: 'realtime', icon: <ClockCircleOutlined />, label: '实时消息' },
    { key: 'query', icon: <SearchOutlined />, label: '消息查询' },
  ]

  // 渲染实时消息模块
  const renderRealtimeMessages = () => (
    <div className="message-content">
      {/* 统计信息 */}
      <div className="message-stats">
        <Row gutter={16}>
          <Col span={6}>
            <Card size="small">
              <div className="stat-item">
                <div className="stat-value">{alarmRecords.length}</div>
                <div className="stat-label">总消息数</div>
              </div>
            </Card>
          </Col>
          <Col span={6}>
            <Card size="small">
              <div className="stat-item">
                <div className="stat-value" style={{ color: '#ff4d4f' }}>
                  {alarmRecords.filter(r => r.alarm_level === 'high').length}
                </div>
                <div className="stat-label">紧急消息</div>
              </div>
            </Card>
          </Col>
          <Col span={6}>
            <Card size="small">
              <div className="stat-item">
                <div className="stat-value" style={{ color: '#faad14' }}>
                  {alarmRecords.filter(r => !processedIds.has(r.id)).length}
                </div>
                <div className="stat-label">未处理</div>
              </div>
            </Card>
          </Col>
          <Col span={6}>
            <Card size="small">
              <div className="stat-item">
                <div className="stat-value" style={{ color: '#52c41a' }}>
                  {processedIds.size}
                </div>
                <div className="stat-label">已处理</div>
              </div>
            </Card>
          </Col>
        </Row>
      </div>

      {/* 筛选栏 */}
      <div className="filter-bar">
        <Space size="middle" wrap>
          <div className="filter-item">
            <span className="filter-label">消息级别：</span>
            <Select
              placeholder="全部"
              style={{ width: 120 }}
              value={messageLevel}
              onChange={setMessageLevel}
              allowClear
              options={[
                { value: 'low', label: '普通' },
                { value: 'medium', label: '重要' },
                { value: 'high', label: '紧急' },
              ]}
            />
          </div>
          <div className="filter-item">
            <span className="filter-label">处理状态：</span>
            <Select
              style={{ width: 120 }}
              value={processStatus}
              onChange={setProcessStatus}
              options={[
                { value: '全部', label: '全部' },
                { value: '已处理', label: '已处理' },
                { value: '未处理', label: '未处理' },
              ]}
            />
          </div>
          <div className="filter-item">
            <span className="filter-label">搜索：</span>
            <Input
              placeholder="消息类型/摄像头"
              style={{ width: 150 }}
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              allowClear
            />
          </div>
          <Button type="primary" ghost onClick={fetchAlarmHistory} icon={<ReloadOutlined />}>
            刷新
          </Button>
          {selectedRowKeys.length > 0 && (
            <Button onClick={batchMarkAsProcessed}>
              批量处理 ({selectedRowKeys.length})
            </Button>
          )}
          <Popconfirm
            title="确定清空所有消息？"
            onConfirm={clearAllMessages}
            okText="确定"
            cancelText="取消"
          >
            <Button danger disabled={alarmRecords.length === 0}>
              清空全部
            </Button>
          </Popconfirm>
        </Space>
      </div>

      {/* 消息列表 */}
      <div className="message-table">
        <Spin spinning={loading}>
          <Table
            columns={messageColumns}
            dataSource={filteredRecords}
            rowKey="id"
            pagination={{
              pageSize: 10,
              showTotal: (total) => `共 ${total} 条`,
              showSizeChanger: false,
            }}
            locale={{ emptyText: <Empty description="暂无报警记录" /> }}
            rowSelection={{
              selectedRowKeys,
              onChange: setSelectedRowKeys,
            }}
          />
        </Spin>
      </div>

      {/* 消息详情 */}
      {selectedAlarm && (
        <Card 
          title="消息详情" 
          className="message-detail-card"
          extra={<Button size="small" onClick={() => setSelectedAlarm(null)}>关闭</Button>}
        >
          <Descriptions column={2} size="small" bordered>
            <Descriptions.Item label="消息ID">{selectedAlarm.id}</Descriptions.Item>
            <Descriptions.Item label="消息类型">
              <Tag color="blue">
                {selectedAlarm.class_name_zh || messageTypeNames[selectedAlarm.class_name] || selectedAlarm.class_name}
              </Tag>
            </Descriptions.Item>
            <Descriptions.Item label="消息级别">
              <Tag color={levelColors[selectedAlarm.alarm_level]}>
                {levelNames[selectedAlarm.alarm_level] || selectedAlarm.alarm_level}
              </Tag>
            </Descriptions.Item>
            <Descriptions.Item label="处理状态">
              {processedIds.has(selectedAlarm.id) ? (
                <Badge status="success" text="已处理" />
              ) : (
                <Badge status="warning" text="未处理" />
              )}
            </Descriptions.Item>
            <Descriptions.Item label="摄像头">{selectedAlarm.camera_id}</Descriptions.Item>
            <Descriptions.Item label="触发时间">
              {dayjs(selectedAlarm.timestamp).format('YYYY-MM-DD HH:mm:ss')}
            </Descriptions.Item>
            <Descriptions.Item label="消息内容" span={2}>
              {isToolDetection(selectedAlarm.class_name) 
                ? `检测到${selectedAlarm.class_name_zh || selectedAlarm.class_name}超时未归位`
                : `检测到${selectedAlarm.class_name_zh || selectedAlarm.class_name}`
              }
            </Descriptions.Item>
          </Descriptions>
          <div style={{ marginTop: 16, textAlign: 'right' }}>
            {!processedIds.has(selectedAlarm.id) && (
              <Button type="primary" onClick={() => markAsProcessed(selectedAlarm.id)} style={{ marginRight: 8 }}>
                标记为已处理
              </Button>
            )}
            <Button danger onClick={() => deleteMessage(selectedAlarm.id)}>
              删除此消息
            </Button>
          </div>
        </Card>
      )}
    </div>
  )

  // 查询相关状态
  const [queryTimeRange, setQueryTimeRange] = useState<[dayjs.Dayjs | null, dayjs.Dayjs | null] | null>(null)
  const [queryLevel, setQueryLevel] = useState<string | undefined>()
  const [queryProcessStatus, setQueryProcessStatus] = useState<string>('all')
  const [queryResults, setQueryResults] = useState<AlarmRecord[]>([])
  const [queryLoading, setQueryLoading] = useState(false)
  const [hasQueried, setHasQueried] = useState(false)

  // 执行查询
  const handleQuery = async () => {
    setQueryLoading(true)
    setHasQueried(true)
    try {
      const params: any = { limit: 100 }
      if (queryLevel) {
        params.level = queryLevel
      }
      
      const response = await axios.get<AlarmHistoryResponse>('/api/alarm/history', { params })
      let records = response.data.records || []
      
      // 按时间范围过滤
      if (queryTimeRange && queryTimeRange[0] && queryTimeRange[1]) {
        const startTime = queryTimeRange[0].valueOf()
        const endTime = queryTimeRange[1].valueOf()
        records = records.filter(r => {
          const recordTime = new Date(r.timestamp).getTime()
          return recordTime >= startTime && recordTime <= endTime
        })
      }
      
      // 按处理状态过滤
      if (queryProcessStatus === 'processed') {
        records = records.filter(r => processedIds.has(r.id))
      } else if (queryProcessStatus === 'unprocessed') {
        records = records.filter(r => !processedIds.has(r.id))
      }
      
      setQueryResults(records)
    } catch (error) {
      console.error('查询失败:', error)
      message.error('查询失败')
    }
    setQueryLoading(false)
  }

  // 渲染消息查询模块
  const renderQueryMessages = () => (
    <div className="query-content">
      <div className="query-sidebar">
        <div className="query-section">
          <div className="section-label">时间范围</div>
          <RangePicker
            showTime
            style={{ width: '100%' }}
            value={queryTimeRange}
            onChange={(dates) => setQueryTimeRange(dates)}
            placeholder={['开始时间', '结束时间']}
          />
        </div>

        <div className="query-section">
          <div className="section-label">消息级别</div>
          <Select 
            style={{ width: '100%' }} 
            placeholder="全部" 
            allowClear
            value={queryLevel}
            onChange={setQueryLevel}
          >
            <Select.Option value="low">普通</Select.Option>
            <Select.Option value="medium">重要</Select.Option>
            <Select.Option value="high">紧急</Select.Option>
          </Select>
        </div>

        <div className="query-section">
          <div className="section-label">处理状态</div>
          <Select 
            style={{ width: '100%' }} 
            value={queryProcessStatus}
            onChange={setQueryProcessStatus}
          >
            <Select.Option value="all">全部</Select.Option>
            <Select.Option value="processed">已处理</Select.Option>
            <Select.Option value="unprocessed">未处理</Select.Option>
          </Select>
        </div>

        <Button 
          type="primary" 
          block 
          style={{ marginTop: 16 }} 
          onClick={handleQuery}
          loading={queryLoading}
        >
          搜索
        </Button>
      </div>

      <div className="query-result" style={{ padding: 16, overflow: 'auto' }}>
        {queryLoading ? (
          <Spin />
        ) : hasQueried ? (
          queryResults.length > 0 ? (
            <Table
              dataSource={queryResults}
              columns={messageColumns}
              rowKey="id"
              size="small"
              pagination={{ pageSize: 10 }}
              scroll={{ x: 800 }}
            />
          ) : (
            <Empty description="未找到符合条件的记录" />
          )
        ) : (
          <Empty description="请先输入查询条件" />
        )}
      </div>
    </div>
  )

  return (
    <div className="message-center-page">
      <Card bordered={false} className="message-card">
        <div className="message-layout">
          {/* 左侧导航 */}
          <div className="message-sidebar">
            <div className="sidebar-title">
              <MessageOutlined style={{ marginRight: 8 }} />
              消息中心
            </div>
            <Menu
              mode="inline"
              selectedKeys={[activeTab]}
              onClick={({ key }) => setActiveTab(key)}
              items={sideMenuItems.map(item => ({
                key: item.key,
                icon: item.icon,
                label: item.label,
              }))}
              style={{ borderRight: 0 }}
            />
          </div>

          {/* 主内容区 */}
          <div className="message-main">
            {activeTab === 'realtime' && renderRealtimeMessages()}
            {activeTab === 'query' && renderQueryMessages()}
          </div>
        </div>
      </Card>
    </div>
  )
}

export default MessageCenter
