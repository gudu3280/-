import { useCallback, useEffect, useState } from 'react'
import {
  Card, Row, Col, Badge, Tag, List, Button, Spin, Alert, Space, Descriptions, Typography,
} from 'antd'
import {
  ReloadOutlined, CloudServerOutlined, VideoCameraOutlined, DatabaseOutlined, ApiOutlined,
} from '@ant-design/icons'
import { systemApi } from '../../services/api'
import './ServiceStatus.css'

const { Text } = Typography

const REFRESH_MS = 10000

const camTagColor: Record<string, string> = {
  connected: 'green',
  connecting: 'orange',
  error: 'red',
  disconnected: 'default',
}
const camTagText: Record<string, string> = {
  connected: '在线',
  connecting: '连接中',
  error: '错误',
  disconnected: '离线',
}

const ServiceStatus = () => {
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string>('')
  const [updatedAt, setUpdatedAt] = useState<string>('')

  const fetchStatus = useCallback(async () => {
    try {
      const res = await systemApi.getServiceStatus()
      setData(res.data)
      setError('')
      setUpdatedAt(new Date().toLocaleTimeString())
    } catch (e: any) {
      setError(e?.message || '无法获取服务状态')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchStatus()
    const t = setInterval(fetchStatus, REFRESH_MS)
    return () => clearInterval(t)
  }, [fetchStatus])

  const backend = data?.backend || {}
  const cameras = data?.cameras || { items: [] }
  const influx = data?.influx || {}
  const apiBase = (import.meta as any).env?.VITE_API_BASE || `${window.location.origin}/api`

  return (
    <div className="service-status-page">
      <div className="ss-header">
        <div className="ss-title">
          <CloudServerOutlined /> 服务状态
          <Text type="secondary" className="ss-updated">
            更新于 {updatedAt || '--'} · 每 {REFRESH_MS / 1000}s 自动刷新
          </Text>
        </div>
        <Button icon={<ReloadOutlined spin={loading} />} onClick={fetchStatus}>立即刷新</Button>
      </div>

      {error && !data && (
        <Alert type="error" showIcon message="后端不可达" description={error} style={{ marginBottom: 16 }} />
      )}

      <Spin spinning={loading && !data}>
        <Row gutter={[16, 16]}>
          {/* 1) 后端 API 连接状态 */}
          <Col xs={24} lg={8}>
            <Card
              className="info-card"
              title={<Space><ApiOutlined />后端 API 连接</Space>}
              extra={<Badge status={error ? 'error' : 'success'} text={error ? '不可达' : '正常'} />}
            >
              <Descriptions column={1} size="small" colon={false}>
                <Descriptions.Item label="连接状态">{error ? '失败' : '成功 (HTTP 200)'}</Descriptions.Item>
                <Descriptions.Item label="开发板 IP"><Text code>{backend.board_ip || '--'}</Text></Descriptions.Item>
                <Descriptions.Item label="平台">{backend.platform || '--'}</Descriptions.Item>
                <Descriptions.Item label="API Base"><Text code copyable>{apiBase}</Text></Descriptions.Item>
                <Descriptions.Item label="局域网入口"><Text code>{backend.web_url_local || '--'}</Text></Descriptions.Item>
                <Descriptions.Item label="隧道入口"><Text code>{backend.web_url_tunnel || '--'}</Text></Descriptions.Item>
                <Descriptions.Item label="运行时长">{backend.uptime_formatted || '--'}</Descriptions.Item>
              </Descriptions>
            </Card>
          </Col>

          {/* 2) 摄像头在线状态 */}
          <Col xs={24} lg={8}>
            <Card
              className="info-card"
              title={<Space><VideoCameraOutlined />摄像头在线</Space>}
              extra={<Badge status={cameras.ok ? 'success' : 'error'} text={`${cameras.connected || 0}/${cameras.total || 0} 在线`} />}
            >
              {cameras.items?.length ? (
                <List
                  size="small"
                  dataSource={cameras.items}
                  renderItem={(c: any) => (
                    <List.Item>
                      <Space direction="vertical" size={0} style={{ width: '100%' }}>
                        <Space>
                          <Tag color={camTagColor[c.status] || 'default'}>{camTagText[c.status] || c.status}</Tag>
                          <Text strong>{c.name}</Text>
                        </Space>
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          {c.id}
                          {c.connected_at ? ` · 连接于 ${String(c.connected_at).replace('T', ' ').slice(0, 19)}` : ''}
                        </Text>
                      </Space>
                    </List.Item>
                  )}
                />
              ) : (
                <Alert type="warning" showIcon message="暂无摄像头" />
              )}
            </Card>
          </Col>

          {/* 3) InfluxDB 大屏对接状态 */}
          <Col xs={24} lg={8}>
            <Card
              className="info-card"
              title={<Space><DatabaseOutlined />InfluxDB 大屏对接</Space>}
              extra={<Badge status={influx.linked ? 'success' : 'error'} text={influx.linked ? '已对接' : '未对接'} />}
            >
              <Descriptions column={1} size="small" colon={false}>
                <Descriptions.Item label="本地上报">
                  <Badge
                    status={influx.local?.ok ? 'success' : 'error'}
                    text={influx.local?.ok
                      ? `正常 · ${influx.local.ping_ms}ms · ${influx.local.last_write_age_s ?? '?'}s 前写入`
                      : `异常 ${influx.local?.error || ''}`}
                  />
                </Descriptions.Item>
                <Descriptions.Item label="隧道域名"><Text code>{influx.tunnel?.domain || '--'}</Text></Descriptions.Item>
                <Descriptions.Item label="隧道连通">
                  <Badge
                    status={influx.tunnel?.ok ? 'success' : 'error'}
                    text={influx.tunnel?.ok ? `正常 · ${influx.tunnel.ping_ms}ms` : `异常 ${influx.tunnel?.error || ''}`}
                  />
                </Descriptions.Item>
                <Descriptions.Item label="大屏=本机库">
                  <Badge
                    status={influx.tunnel?.matches_local ? 'success' : 'error'}
                    text={influx.tunnel?.matches_local ? '一致' : '不一致'}
                  />
                </Descriptions.Item>
                <Descriptions.Item label="最近计数">
                  {influx.local?.last_point
                    ? `报警 ${influx.local.last_point.alarm_count ?? '-'} / 吸烟 ${influx.local.last_point.smoking_count ?? '-'} / 跌倒 ${influx.local.last_point.fallen_count ?? '-'}`
                    : '--'}
                </Descriptions.Item>
              </Descriptions>
            </Card>
          </Col>
        </Row>
      </Spin>
    </div>
  )
}

export default ServiceStatus
