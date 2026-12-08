<template>
	<view class="page" :class="'t-' + themeName">
		<!-- 状态卡片 -->
		<view class="status-card anim-fade-up" :class="statusClass">
			<view class="status-left">
				<view class="status-icon-wrap">
					<text class="status-icon-text">{{ statusIconText }}</text>
				</view>
			</view>
			<view class="status-info">
				<text class="status-title">{{ statusTitle }}</text>
				<text class="status-desc">{{ statusDesc }}</text>
			</view>
		</view>
		
		<!-- 摄像头选择 -->
		<view class="camera-section anim-fade-up delay-1">
			<text class="g-section-title">摄像头</text>
			<scroll-view scroll-x class="camera-list">
				<view 
					class="camera-item g-tap-feedback" 
					v-for="camera in cameras" 
					:key="camera.id"
					:class="{ active: selectedCamera === camera.id }"
					@click="selectCamera(camera.id)"
				>
					<view class="cam-dot" :class="{ on: selectedCamera === camera.id }"></view>
					<text class="camera-name">{{ camera.name }}</text>
				</view>
				<view class="g-empty-text" v-if="cameras.length === 0" style="padding: 30rpx;">暂无摄像头</view>
			</scroll-view>
		</view>
		
		<!-- 工具状态列表 -->
		<view class="tools-section">
			<view class="section-header">
				<text class="g-section-title">工具归位状态</text>
				<view class="refresh-btn g-tap-feedback" @click="refreshStatus">
					<text class="refresh-text">刷新</text>
				</view>
			</view>
			
			<view class="tools-list" v-if="toolStatus.length > 0">
				<view 
					class="tool-item g-card g-tap-feedback anim-fade-up" 
					v-for="(tool, index) in toolStatus" 
					:key="tool.id"
					:class="tool.statusClass"
					:style="{ animationDelay: (index * 60) + 'ms' }"
				>
					<view class="tool-status-bar" :class="tool.statusClass"></view>
					<view class="tool-body">
						<view class="tool-header">
							<text class="tool-name">{{ tool.name }}</text>
							<text class="g-tag" :class="tool.statusClass">{{ tool.statusText }}</text>
						</view>
						<text class="tool-detail" v-if="tool.timeout">超时: {{ tool.timeout }}秒</text>
					</view>
				</view>
			</view>
			
			<view class="g-empty" v-else>
				<view class="g-empty-icon">
					<text style="font-size: 48rpx; color: #9CA3AF;">T</text>
				</view>
				<text class="g-empty-text">{{ loading ? '加载中...' : '暂无工具状态' }}</text>
				<view class="empty-action" v-if="!loading && selectedCamera">
					<button class="action-btn" @click="createDefaultRegions">创建默认区域</button>
				</view>
			</view>
		</view>
		
		<!-- 超时报警 -->
		<view class="alarm-section" v-if="timeoutAlarms.length > 0">
			<text class="g-section-title">超时报警</text>
			<view class="alarm-list">
				<view 
					class="alarm-item g-card g-tap-feedback anim-fade-up" 
					v-for="(alarm, index) in timeoutAlarms" 
					:key="index"
					:style="{ animationDelay: (index * 60) + 'ms' }"
				>
					<view class="alarm-bar g-tag-danger"></view>
					<view class="alarm-content">
						<text class="alarm-title">{{ alarm.toolName }} 超时未归位</text>
						<text class="alarm-time">{{ alarm.time }}</text>
					</view>
				</view>
			</view>
		</view>
		
		<!-- 操作按钮 -->
		<view class="action-section">
			<button class="primary-btn g-tap-feedback" @click="startDetection" :disabled="!selectedCamera">开始检测</button>
			<button class="secondary-btn g-tap-feedback" @click="clearMemory" :disabled="!selectedCamera">清除记忆</button>
		</view>
		
		<view class="bottom-placeholder"></view>
	</view>
</template>

<script>
import { getCameraList, getToolDetectionStatus, createDefaultRegions, clearToolMemory } from '@/utils/api.js'
import themeMixin from '@/mixins/theme.js'

export default {
	mixins: [themeMixin],
	data() {
		return {
			loading: false,
			cameras: [],
			selectedCamera: '',
			toolStatus: [],
			timeoutAlarms: [],
			isDetecting: false,
			toolNames: {
				'multimeter': { name: '万用表', icon: 'M' },
				'longnosepliers': { name: '尖嘴钳', icon: 'L' },
				'screwdriver': { name: '螺丝刀', icon: 'S' },
				'wirestripper': { name: '剥线钳', icon: 'W' }
			}
		}
	},
	computed: {
		statusClass() {
			if (this.timeoutAlarms.length > 0) return 'status-danger'
			if (this.toolStatus.some(t => t.status === 'timeout')) return 'status-warning'
			if (this.toolStatus.some(t => t.status === 'unreturned')) return 'status-info'
			return 'status-normal'
		},
		statusIconText() {
			if (this.timeoutAlarms.length > 0) return '!'
			if (this.toolStatus.some(t => t.status === 'timeout')) return '!'
			if (this.toolStatus.some(t => t.status === 'unreturned')) return 'i'
			return 'OK'
		},
		statusTitle() {
			if (this.timeoutAlarms.length > 0) return '存在超时报警'
			if (this.toolStatus.some(t => t.status === 'timeout')) return '有工具超时'
			if (this.toolStatus.some(t => t.status === 'unreturned')) return '有工具未归位'
			return '所有工具已归位'
		},
		statusDesc() {
			const timeout = this.toolStatus.filter(t => t.status === 'timeout').length
			const unreturned = this.toolStatus.filter(t => t.status === 'unreturned').length
			const returned = this.toolStatus.filter(t => t.status === 'returned').length
			if (timeout > 0) return `${timeout}个超时，${unreturned}个未归位，${returned}个已归位`
			if (unreturned > 0) return `${unreturned}个未归位，${returned}个已归位`
			if (this.toolStatus.length > 0) return `${returned}个工具全部归位`
			return '请选择摄像头查看工具状态'
		}
	},
	onLoad() { this.loadCameras() },
	onShow() { if (this.selectedCamera) this.loadToolStatus() },
	methods: {
		async loadCameras() {
			try {
				const data = await getCameraList()
				this.cameras = (data.cameras || []).map(c => ({ id: c.id, name: c.name || c.id }))
				if (this.cameras.length > 0 && !this.selectedCamera) this.selectCamera(this.cameras[0].id)
			} catch (e) { console.error('获取摄像头列表失败:', e) }
		},
		selectCamera(id) { this.selectedCamera = id; this.loadToolStatus() },
		async loadToolStatus() {
			if (!this.selectedCamera) return
			this.loading = true
			try {
				const data = await getToolDetectionStatus(this.selectedCamera)
				this.isDetecting = data.is_detecting || false
				this.toolStatus = []
				this.timeoutAlarms = []
				
				if (data.all_tools && data.all_tools.length > 0) {
					data.all_tools.forEach(tool => {
						const info = this.toolNames[tool.class_name] || { name: tool.class_name_zh || tool.class_name, icon: '?' }
						let statusText = '', statusClass = ''
						switch (tool.status) {
							case 'timeout': statusText = '超时'; statusClass = 'g-tag-danger'; break
							case 'unreturned': statusText = '未归位'; statusClass = 'g-tag-info'; break
							case 'returned': statusText = '已归位'; statusClass = 'g-tag-success'; break
							case 'no_region': statusText = '未配置'; statusClass = 'g-tag-warning'; break
							default: statusText = '未知'; statusClass = 'g-tag-info'
						}
						this.toolStatus.push({ id: tool.class_name, name: info.name, status: tool.status, statusText, statusClass, timeout: 0 })
					})
				} else {
					const unreturnedSet = new Set(data.unreturned_tools || [])
					const timeoutSet = new Set(data.timeout_tools || [])
					const regionSet = new Set(data.regions || [])
					const allClasses = data.all_tool_classes || Object.keys(this.toolNames)
					allClasses.forEach(toolId => {
						const info = this.toolNames[toolId] || { name: toolId, icon: '?' }
						let status, statusText, statusClass
						if (timeoutSet.has(toolId)) { status = 'timeout'; statusText = '超时'; statusClass = 'g-tag-danger' }
						else if (unreturnedSet.has(toolId)) { status = 'unreturned'; statusText = '未归位'; statusClass = 'g-tag-info' }
						else if (regionSet.has(toolId)) { status = 'returned'; statusText = '已归位'; statusClass = 'g-tag-success' }
						else { status = 'no_region'; statusText = '未配置'; statusClass = 'g-tag-warning' }
						this.toolStatus.push({ id: toolId, name: info.name, status, statusText, statusClass, timeout: 0 })
					})
				}
				
				if (data.timeout_tools && data.timeout_tools.length > 0) {
					data.timeout_tools.forEach(toolId => {
						const info = this.toolNames[toolId] || { name: toolId }
						this.timeoutAlarms.push({ toolName: info.name, time: new Date().toLocaleTimeString() })
					})
				}
			} catch (e) {
				console.error('获取工具状态失败:', e)
				uni.showToast({ title: '获取状态失败', icon: 'none' })
			} finally { this.loading = false }
		},
		refreshStatus() { this.loadToolStatus() },
		async createDefaultRegions() {
			if (!this.selectedCamera) return
			uni.showLoading({ title: '创建中...' })
			try {
				await createDefaultRegions(this.selectedCamera)
				uni.showToast({ title: '创建成功', icon: 'success' })
				this.loadToolStatus()
			} catch (e) { uni.showToast({ title: '创建失败', icon: 'none' }) }
			finally { uni.hideLoading() }
		},
		startDetection() {
			if (!this.selectedCamera) { uni.showToast({ title: '请先选择摄像头', icon: 'none' }); return }
			uni.showModal({ title: '开始检测', content: '请在Web端查看实时工具归位检测视频流', showCancel: false })
		},
		async clearMemory() {
			if (!this.selectedCamera) return
			uni.showModal({
				title: '确认清除', content: '确定要清除工具检测记忆吗？',
				success: async (res) => {
					if (res.confirm) {
						uni.showLoading({ title: '清除中...' })
						try { await clearToolMemory(this.selectedCamera); uni.showToast({ title: '清除成功', icon: 'success' }); this.loadToolStatus() }
						catch (e) { uni.showToast({ title: '清除失败', icon: 'none' }) }
						finally { uni.hideLoading() }
					}
				}
			})
		}
	}
}
</script>

<style scoped>
.page { min-height: 100vh; background: #FAFAFA; padding-bottom: 20rpx; }

.status-card { display: flex; align-items: center; margin: 20rpx; padding: 32rpx; border-radius: 32rpx; }
.status-card.status-normal { background: linear-gradient(135deg, #10B981 0%, #34D399 100%); }
.status-card.status-info { background: linear-gradient(135deg, #3B82F6 0%, #60A5FA 100%); }
.status-card.status-warning { background: linear-gradient(135deg, #F59E0B 0%, #FBBF24 100%); }
.status-card.status-danger { background: linear-gradient(135deg, #EF4444 0%, #F87171 100%); }
.status-left { margin-right: 24rpx; }
.status-icon-wrap { width: 80rpx; height: 80rpx; background: rgba(255,255,255,0.2); border-radius: 50%; display: flex; align-items: center; justify-content: center; }
.status-icon-text { font-size: 32rpx; font-weight: 700; color: #fff; }
.status-info { flex: 1; }
.status-title { display: block; font-size: 32rpx; font-weight: 600; color: #fff; margin-bottom: 8rpx; }
.status-desc { font-size: 24rpx; color: rgba(255,255,255,0.85); }

.camera-section { margin: 20rpx; }
.camera-list { white-space: nowrap; }
.camera-item { display: inline-flex; align-items: center; padding: 16rpx 28rpx; background: #FFFFFF; border-radius: 16rpx; margin-right: 12rpx; box-shadow: 0 2rpx 8rpx rgba(249, 115, 22, 0.04); border: 2rpx solid transparent; }
.camera-item.active { border-color: #1F2937; background: rgba(249, 115, 22, 0.04); }
.cam-dot { width: 12rpx; height: 12rpx; border-radius: 50%; background: #9CA3AF; margin-right: 10rpx; }
.cam-dot.on { background: #10B981; }
.camera-name { font-size: 26rpx; color: #1F2937; }

.tools-section { margin: 20rpx; }
.section-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16rpx; }
.refresh-btn { padding: 8rpx 20rpx; border-radius: 16rpx; background: #FFFFFF; box-shadow: 0 2rpx 8rpx rgba(249, 115, 22, 0.04); }
.refresh-text { font-size: 24rpx; color: #1F2937; }
.tools-list { display: flex; flex-direction: column; gap: 12rpx; }
.tool-item { display: flex; overflow: hidden; opacity: 0; animation: fadeInUp 300ms ease forwards; }
.tool-status-bar { width: 6rpx; flex-shrink: 0; }
.tool-status-bar.g-tag-danger { background: #EF4444; }
.tool-status-bar.g-tag-warning { background: #F59E0B; }
.tool-status-bar.g-tag-success { background: #10B981; }
.tool-status-bar.g-tag-info { background: #3B82F6; }
.tool-body { flex: 1; padding: 24rpx; }
.tool-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8rpx; }
.tool-name { font-size: 30rpx; font-weight: 600; color: #1F2937; }
.tool-detail { font-size: 24rpx; color: #9CA3AF; }

.empty-action { margin-top: 20rpx; }
.action-btn { background: #1F2937; color: #fff; font-size: 26rpx; padding: 16rpx 32rpx; border-radius: 16rpx; border: none; }

.alarm-section { margin: 20rpx; }
.alarm-list { display: flex; flex-direction: column; gap: 12rpx; }
.alarm-item { display: flex; overflow: hidden; opacity: 0; animation: fadeInUp 300ms ease forwards; }
.alarm-bar { width: 6rpx; flex-shrink: 0; }
.alarm-content { flex: 1; padding: 24rpx; }
.alarm-title { display: block; font-size: 28rpx; color: #1F2937; margin-bottom: 4rpx; }
.alarm-time { font-size: 24rpx; color: #9CA3AF; }

.action-section { margin: 20rpx; display: flex; gap: 16rpx; }
.primary-btn { flex: 1; background: #1F2937; color: #fff; font-size: 30rpx; padding: 24rpx; border-radius: 16rpx; border: none; }
.secondary-btn { flex: 1; background: #FFFFFF; color: #6B7280; font-size: 30rpx; padding: 24rpx; border-radius: 16rpx; border: 2rpx solid #E5E7EB; }
.bottom-placeholder { height: 40rpx; }
</style>
