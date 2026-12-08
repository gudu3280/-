import { useState, useMemo, useRef, useCallback } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useIsMobile } from '@/hooks/useIsMobile'
import { Layout, Button, Tabs } from 'antd'
import {
  VideoCameraOutlined,
  AlertOutlined,
  SettingOutlined,
  HomeOutlined,
  MessageOutlined,
  ToolOutlined,
  HolderOutlined,
  CloudServerOutlined,
} from '@ant-design/icons'
import './MainLayout.css'

const { Header, Sider, Content } = Layout

// 标签页配置
interface TabItem {
  key: string
  label: string
  closable: boolean
}

// 所有页面配置
const pageConfig: Record<string, { label: string; icon: React.ReactNode; closable: boolean }> = {
  '/': { label: '首页', icon: <HomeOutlined />, closable: false },
  '/camera': { label: '摄像头监控', icon: <VideoCameraOutlined />, closable: true },
  '/alarm': { label: '报警管理', icon: <AlertOutlined />, closable: true },
  '/message': { label: '消息中心', icon: <MessageOutlined />, closable: true },
  '/system': { label: '系统配置', icon: <SettingOutlined />, closable: true },
  '/service-status': { label: '服务状态', icon: <CloudServerOutlined />, closable: true },
  '/tool-detection': { label: '工具归位检测', icon: <ToolOutlined />, closable: true },
}

// 菜单项类型
interface MenuItem {
  key: string
  icon: React.ReactNode
  label: string
}

const MainLayout = () => {
  const location = useLocation()
  const navigate = useNavigate()
  // 移动端适配：窄屏下隐藏侧栏，菜单改为首页内容区顶部面板
  const isMobile = useIsMobile()
  
  // 已打开的标签页keys（不包括首页）
  const [openedTabs, setOpenedTabs] = useState<string[]>([])
  
  // 拖拽状态
  const dragIndexRef = useRef<number | null>(null)
  const [dragOverIndex, setDragOverIndex] = useState<number | null>(null)

  // 当前激活的标签页
  const activeKey = location.pathname

  // 计算当前需要显示的标签页列表（首页始终在第一位）
  const tabs = useMemo(() => {
    const tabsList: TabItem[] = [{ key: '/', label: '首页', closable: false }]
    
    // 添加已打开的标签页
    openedTabs.forEach(key => {
      if (key !== '/' && pageConfig[key]) {
        tabsList.push({
          key,
          label: pageConfig[key].label,
          closable: pageConfig[key].closable
        })
      }
    })
    
    // 确保当前路由在列表中
    if (activeKey !== '/' && pageConfig[activeKey] && !tabsList.find(t => t.key === activeKey)) {
      tabsList.push({
        key: activeKey,
        label: pageConfig[activeKey].label,
        closable: pageConfig[activeKey].closable
      })
      // 添加到已打开列表
      setOpenedTabs(prev => [...prev, activeKey])
    }
    
    return tabsList
  }, [activeKey, openedTabs])

  // 公共应用菜单项
  const publicAppItems: MenuItem[] = [
    { key: '/camera', icon: <VideoCameraOutlined style={{ fontSize: 24, color: '#fa8c16' }} />, label: '摄像头监控' },
    { key: '/message', icon: <MessageOutlined style={{ fontSize: 24, color: '#13c2c2' }} />, label: '消息中心' },
    { key: '/tool-detection', icon: <ToolOutlined style={{ fontSize: 24, color: '#eb2f96' }} />, label: '工具归位检测' },
  ]

  // 基础管理菜单项
  const baseManageItems: MenuItem[] = [
    { key: '/system', icon: <SettingOutlined style={{ fontSize: 20, color: '#1890ff' }} />, label: '系统配置' },
    { key: '/service-status', icon: <CloudServerOutlined style={{ fontSize: 20, color: '#52c41a' }} />, label: '服务状态' },
  ]

  // 处理菜单点击
  const handleMenuClick = (key: string) => {
    if (key.startsWith('/')) {
      // 添加到已打开列表
      if (!openedTabs.includes(key) && key !== '/') {
        setOpenedTabs(prev => [...prev, key])
      }
      navigate(key)
    }
  }

  // 处理标签页切换
  const handleTabChange = (key: string) => {
    navigate(key)
  }

  // 处理标签页关闭
  const handleTabClose = (targetKey: string) => {
    const newOpenedTabs = openedTabs.filter(key => key !== targetKey)
    setOpenedTabs(newOpenedTabs)
    
    // 如果关闭的是当前激活的标签页，切换到首页
    if (activeKey === targetKey) {
      navigate('/')
    }
  }

  // 拖拽开始
  const handleDragStart = useCallback((index: number, e: React.DragEvent) => {
    // 首页（index=0）不可拖动
    if (index === 0) {
      e.preventDefault()
      return
    }
    dragIndexRef.current = index
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(index))
  }, [])

  // 拖拽进入
  const handleDragEnter = useCallback((index: number) => {
    // 不能拖到首页位置
    if (index === 0) return
    
    if (dragIndexRef.current !== null && dragIndexRef.current !== index) {
      setDragOverIndex(index)
    }
  }, [])

  // 拖拽离开
  const handleDragLeave = useCallback(() => {
    setDragOverIndex(null)
  }, [])

  // 拖拽结束
  const handleDragEnd = useCallback(() => {
    dragIndexRef.current = null
    setDragOverIndex(null)
  }, [])

  // 放置
  const handleDrop = useCallback((dropIndex: number) => {
    // 不能拖到首页位置
    if (dropIndex === 0) return
    
    const dragIndex = dragIndexRef.current
    if (dragIndex === null || dragIndex === dropIndex || dragIndex === 0) return
    
    // 重新排序openedTabs（注意：tabs[0]是首页，openedTabs从index 1开始对应）
    const dragTabIndex = dragIndex - 1 // 转换为openedTabs的索引
    const dropTabIndex = dropIndex - 1
    
    const newOpenedTabs = [...openedTabs]
    const [draggedItem] = newOpenedTabs.splice(dragTabIndex, 1)
    newOpenedTabs.splice(dropTabIndex, 0, draggedItem)
    
    setOpenedTabs(newOpenedTabs)
    setDragOverIndex(null)
    dragIndexRef.current = null
  }, [openedTabs])

  // 渲染可拖拽的标签
  const renderTabLabel = (tab: TabItem, index: number) => {
    const isHome = tab.key === '/'
    const isDragging = dragIndexRef.current === index
    const isDragOver = dragOverIndex === index
    
    return (
      <div
        className={`tab-label-wrapper ${isHome ? 'not-draggable' : 'draggable'} ${isDragging ? 'dragging' : ''} ${isDragOver ? 'drag-over' : ''}`}
        draggable={!isHome}
        onDragStart={(e) => handleDragStart(index, e)}
        onDragEnter={() => handleDragEnter(index)}
        onDragLeave={handleDragLeave}
        onDragEnd={handleDragEnd}
        onDrop={() => handleDrop(index)}
        onDragOver={(e) => {
          e.preventDefault()
          e.dataTransfer.dropEffect = 'move'
        }}
      >
        {!isHome && <HolderOutlined className="drag-handle" />}
        <span className="tab-label">
          {pageConfig[tab.key]?.icon}
          <span>{tab.label}</span>
        </span>
      </div>
    )
  }

  // 菜单面板（桌面端侧栏 / 移动端首页顶部 复用）
  const menuPanel = (
    <>
      <div className="menu-section">
        <div className="menu-title">
          <span className="title-indicator" />
          公共应用
        </div>
        <div className="app-grid">
          {publicAppItems.map((item) => (
            <div
              key={item.key}
              className={`app-item ${activeKey === item.key ? 'active' : ''}`}
              onClick={() => handleMenuClick(item.key)}
            >
              <div className="app-icon">{item.icon}</div>
              <div className="app-label">{item.label}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="menu-section">
        <div className="menu-title">
          <span className="title-indicator" />
          基础管理
        </div>
        <div className="side-menu-custom">
          {baseManageItems.map((item) => (
            <div
              key={item.key}
              className={`menu-item ${activeKey === item.key ? 'active' : ''}`}
              onClick={() => handleMenuClick(item.key)}
            >
              <span className="menu-icon">{item.icon}</span>
              <span className="menu-label">{item.label}</span>
            </div>
          ))}
        </div>
      </div>
    </>
  )

  return (
    <Layout className="main-layout">
      {/* 顶部导航栏 */}
      <Header className="header">
        <div className="header-left">
          <div className="logo" onClick={() => navigate('/')}>
            {isMobile ? '安全巡检系统' : '基于 WISE-loT平台的化工车间安全巡检系统'}
          </div>
        </div>
        <div className="header-right">
          <div className="header-actions">
            <Button type="text" icon={<SettingOutlined />} onClick={() => handleMenuClick('/system')} />
          </div>
        </div>
      </Header>

      {/* 标签页栏 */}
      <div className="tabs-bar">
        <Tabs
          type="editable-card"
          hideAdd
          activeKey={activeKey}
          onChange={handleTabChange}
          items={tabs.map((tab, index) => ({
            key: tab.key,
            label: renderTabLabel(tab, index),
            closable: tab.closable,
          }))}
          onEdit={(targetKey, action) => {
            if (action === 'remove' && typeof targetKey === 'string') {
              handleTabClose(targetKey)
            }
          }}
          className="main-tabs"
        />
      </div>

      <Layout>
        {/* 左侧菜单 - 只在首页且非移动端显示 */}
        {activeKey === '/' && !isMobile && (
          <Sider width={240} className="sider">
            {menuPanel}
          </Sider>
        )}

        {/* 主内容区 */}
        <Content className="content">
          {/* 移动端首页：菜单面板置顶 */}
          {activeKey === '/' && isMobile && (
            <div className="mobile-menu-panel">{menuPanel}</div>
          )}
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}

export default MainLayout
