<template>
	<view class="page" :class="'t-' + themeName">
		<!-- 用户信息 -->
		<view class="user-section anim-fade-up">
			<view class="user-bg g-gradient-primary"></view>
			<view class="user-content">
				<view class="user-info">
					<view class="avatar">
						<text class="avatar-text">管</text>
					</view>
					<view class="user-detail">
						<text class="username">系统管理员</text>
						<text class="user-role">安全管理员</text>
					</view>
				</view>
				<view class="connection-status" :class="isConnected ? 'connected' : 'disconnected'">
					<view class="conn-dot" :class="isConnected ? 'on' : 'off'"></view>
					<text>{{ isConnected ? '已连接' : '未连接' }}</text>
				</view>
			</view>
		</view>
		
		<!-- 快捷统计 -->
		<view class="stats-section anim-fade-up delay-1">
			<view class="g-card stats-card">
				<view class="stat-item g-tap-feedback" @click="goTo('/pages/alarm/alarm')">
					<text class="stat-value">{{ alarmCount }}</text>
					<text class="stat-label">告警记录</text>
				</view>
				<view class="stat-divider"></view>
				<view class="stat-item g-tap-feedback" @click="goTo('/pages/tool/tool')">
					<text class="stat-value">{{ toolCount }}</text>
					<text class="stat-label">工具监控</text>
				</view>
				<view class="stat-divider"></view>
				<view class="stat-item">
					<text class="stat-value">{{ cameraCount }}</text>
					<text class="stat-label">摄像头</text>
				</view>
			</view>
		</view>
		
		<!-- 功能菜单 -->
		<view class="menu-section anim-fade-up delay-2">
			<text class="g-section-title">功能入口</text>
			<view class="g-card menu-list">
				<view class="menu-item g-tap-feedback" v-for="(item, i) in menuItems" :key="i" @click="goTo(item.url)">
					<view class="menu-icon-wrap" :style="{ background: item.bg }">
						<text class="menu-icon-text" :style="{ color: item.color }">{{ item.label }}</text>
					</view>
					<view class="menu-content">
						<text class="menu-title">{{ item.title }}</text>
						<text class="menu-desc">{{ item.desc }}</text>
					</view>
					<text class="menu-arrow">›</text>
				</view>
			</view>
		</view>
		
		<!-- 系统设置 -->
		<view class="menu-section anim-fade-up delay-3">
			<text class="g-section-title">系统设置</text>
			<view class="g-card menu-list">
				<view class="menu-item g-tap-feedback" @click="showServerConfig">
					<view class="menu-icon-wrap" style="background: #F3F4F6;">
						<text class="menu-icon-text" style="color: #64748B;">SV</text>
					</view>
					<view class="menu-content">
						<text class="menu-title">服务器配置</text>
						<text class="menu-desc" :class="{ 'text-success': isConnected, 'text-tertiary': !isConnected }">{{ serverAddress || '点击配置服务器地址' }}</text>
					</view>
					<text class="menu-arrow">›</text>
				</view>
				<view class="menu-item g-tap-feedback" @click="testConnection">
					<view class="menu-icon-wrap" style="background: #F3F4F6;">
						<text class="menu-icon-text" style="color: #64748B;">TS</text>
					</view>
					<view class="menu-content">
						<text class="menu-title">测试连接</text>
						<text class="menu-desc">检查服务器连接状态</text>
					</view>
					<text class="menu-arrow">›</text>
				</view>
				<view class="menu-item g-tap-feedback" @click="clearCache">
				<view class="menu-icon-wrap" style="background: #F3F4F6;">
					<text class="menu-icon-text" style="color: #64748B;">CC</text>
				</view>
				<view class="menu-content">
					<text class="menu-title">清除缓存</text>
					<text class="menu-desc">清理本地缓存数据</text>
				</view>
				<text class="menu-arrow">›</text>
			</view>
			<view class="menu-item g-tap-feedback" @click="showThemePicker">
				<view class="menu-icon-wrap" style="background: rgba(249, 115, 22, 0.1);">
					<text class="menu-icon-text" style="color: #F97316;">TH</text>
				</view>
				<view class="menu-content">
					<text class="menu-title">主题切换</text>
					<text class="menu-desc">{{ currentThemeName }}</text>
				</view>
				<text class="menu-arrow">›</text>
			</view>
			</view>
		</view>
		
		<!-- 关于 -->
		<view class="menu-section anim-fade-up delay-4">
			<text class="g-section-title">关于</text>
			<view class="g-card menu-list">
				<view class="menu-item g-tap-feedback" @click="showAbout">
					<view class="menu-icon-wrap" style="background: #F3F4F6;">
						<text class="menu-icon-text" style="color: #64748B;">AB</text>
					</view>
					<view class="menu-content">
						<text class="menu-title">关于系统</text>
						<text class="menu-desc">版本 {{ version }}</text>
					</view>
					<text class="menu-arrow">›</text>
				</view>
			</view>
		</view>
		
		<view class="footer">
			<text class="footer-text">AIoT工业现场危险行为感知系统</text>
			<text class="footer-version">v{{ version }}</text>
		</view>
		
		<view class="tabbar-placeholder"></view>
		<custom-tabbar :current="2" />
		
		<!-- 主题选择弹窗 -->
		<view class="theme-mask" v-if="showThemeModal" @click="showThemeModal = false"></view>
		<view class="theme-modal" :class="{ show: showThemeModal }">
			<view class="theme-modal-header">
				<text class="theme-modal-title">选择主题</text>
				<text class="theme-modal-close" @click="showThemeModal = false">x</text>
			</view>
			<view class="theme-options">
				<view 
					class="theme-option g-tap-feedback" 
					v-for="t in themeOptions" 
					:key="t.key"
					:class="{ active: themeName === t.key }"
					@click="selectTheme(t.key)"
				>
					<view class="theme-preview" :style="{ background: t.previewBg }">
						<view class="preview-dot" :style="{ background: t.previewAccent }"></view>
					</view>
					<view class="theme-option-info">
						<text class="theme-option-name">{{ t.name }}</text>
						<text class="theme-option-desc">{{ t.desc }}</text>
					</view>
					<view class="theme-check" v-if="themeName === t.key"></view>
				</view>
			</view>
		</view>
	</view>
</template>

<script>
import CustomTabbar from '@/components/custom-tabbar/custom-tabbar.vue'
import { setServerUrl, getCurrentServerUrl, testConnection as testApi, getAlarmCount, getCameraList } from '@/utils/api.js'
import themeMixin from '@/mixins/theme.js'

export default {
	components: { CustomTabbar },
	mixins: [themeMixin],
	data() {
		return {
			version: '2.0.0',
			serverAddress: '',
			isConnected: false,
			alarmCount: 0,
			cameraCount: 0,
			toolCount: 4,
			showThemeModal: false,
			themeOptions: [
				{ key: 'light', name: '浅色', desc: '清爽明亮', previewBg: '#FAFAFA', previewAccent: '#F97316' },
				{ key: 'dark', name: '深色', desc: '夜间护眼', previewBg: '#161622', previewAccent: '#F97316' },
				{ key: 'warm', name: '暖色', desc: '米黄护眼', previewBg: '#FFF8F0', previewAccent: '#F97316' },
				{ key: 'mint', name: '护眼绿', desc: '自然舒适', previewBg: '#F0F7F4', previewAccent: '#F97316' },
			],
			menuItems: [
				{ title: '工具归位检测', desc: '查看工具归位状态和超时报警', url: '/pages/tool/tool', bg: '#F5F3FF', color: '#8B5CF6', label: 'TL' },
				{ title: '告警记录', desc: '查看历史告警信息', url: '/pages/alarm/alarm', bg: '#FEF2F2', color: '#EF4444', label: 'AL' },
				{ title: '消息中心', desc: '查看系统消息通知', url: '/pages/message/message', bg: '#EFF6FF', color: '#3B82F6', label: 'MS' }
			]
		}
	},
	computed: {
		currentThemeName() {
			const t = this.themeOptions.find(t => t.key === this.themeName)
			return t ? t.name : '浅色'
		}
	},
	onShow() {
		this.initTheme()
		this.serverAddress = getCurrentServerUrl() || ''
		this.checkConnection()
		this.loadStats()
	},
	methods: {
		async loadStats() {
			try {
				const alarmData = await getAlarmCount()
				this.alarmCount = alarmData.count || 0
				const cameraData = await getCameraList()
				this.cameraCount = (cameraData.cameras || []).length
			} catch (e) { console.error('获取统计数据失败:', e) }
		},
		goTo(url) {
			const tabbarPages = ['/pages/index/index', '/pages/message/message', '/pages/my/my']
			if (tabbarPages.includes(url)) uni.switchTab({ url })
			else uni.navigateTo({ url })
		},
		showServerConfig() {
			uni.showModal({
				title: '服务器配置', editable: true, placeholderText: '例如: https://lab-safety.chengjiaxi.top',
				content: this.serverAddress,
				success: (res) => {
					if (res.confirm && res.content) {
						const url = res.content.trim().replace(/\/$/, '')
						this.serverAddress = url
						setServerUrl(url)
						uni.showToast({ title: '配置成功', icon: 'success' })
						setTimeout(() => this.checkConnection(), 500)
					}
				}
			})
		},
		async checkConnection() {
			if (!this.serverAddress) { this.isConnected = false; return }
			const result = await testApi()
			this.isConnected = result.success
		},
		async testConnection() {
			if (!this.serverAddress) { uni.showToast({ title: '请先配置服务器地址', icon: 'none' }); return }
			uni.showLoading({ title: '测试中...' })
			const result = await testApi()
			uni.hideLoading()
			if (result.success) {
				this.isConnected = true
				this.loadStats()
				uni.showModal({ title: '连接成功', content: `服务器响应正常\n累计检测: ${result.data.total || 0} 次\n危险检测: ${result.data.danger || 0} 次`, showCancel: false })
			} else {
				this.isConnected = false
				uni.showModal({ title: '连接失败', content: '无法连接到服务器，请检查网络和地址', showCancel: false })
			}
		},
		clearCache() {
			uni.showModal({
				title: '提示', content: '确定要清除缓存吗？',
				success: (res) => {
					if (res.confirm) {
						uni.clearStorageSync()
						this.serverAddress = ''; this.isConnected = false; this.alarmCount = 0; this.cameraCount = 0
						uni.showToast({ title: '清除成功', icon: 'success' })
					}
				}
			})
		},
		showAbout() {
			uni.showModal({ title: '关于系统', content: '基于AIoT的工业现场设备互联与产线危险行为实时感知系统\n\n版本: v' + this.version + '\n\n功能:\n- 火焰检测\n- 行为识别\n- 安全着装检测\n- 工具归位检测\n- 实时告警通知', showCancel: false })
		},
		showThemePicker() {
			this.showThemeModal = true
		},
		selectTheme(key) {
			this.switchTheme(key)
			this.showThemeModal = false
			uni.showToast({ title: '已切换至' + this.currentThemeName + '主题', icon: 'none' })
		}
	}
}
</script>

<style scoped>
.page { min-height: 100vh; background: #FAFAFA; }

.user-section { position: relative; margin: 20rpx; border-radius: 32rpx; overflow: hidden; }
.user-bg { position: absolute; top: 0; left: 0; right: 0; bottom: 0; }
.user-content { position: relative; z-index: 1; display: flex; align-items: center; justify-content: space-between; padding: 44rpx 36rpx; }
.user-info { display: flex; align-items: center; }
.avatar { width: 96rpx; height: 96rpx; border-radius: 50%; background: rgba(255,255,255,0.15); display: flex; align-items: center; justify-content: center; margin-right: 24rpx; backdrop-filter: blur(10px); }
.avatar-text { font-size: 40rpx; color: #fff; font-weight: 700; }
.user-detail { display: flex; flex-direction: column; }
.username { font-size: 36rpx; font-weight: 700; color: #fff; margin-bottom: 6rpx; }
.user-role { font-size: 24rpx; color: rgba(255,255,255,0.6); }
.connection-status { display: flex; align-items: center; gap: 8rpx; padding: 8rpx 20rpx; border-radius: 20rpx; background: rgba(255,255,255,0.1); }
.conn-dot { width: 12rpx; height: 12rpx; border-radius: 50%; }
.conn-dot.on { background: #10B981; animation: pulse 2s infinite; }
.conn-dot.off { background: #EF4444; }
.connection-status text { font-size: 22rpx; color: rgba(255,255,255,0.8); }

.stats-section { margin: 0 20rpx 20rpx; }
.stats-card { display: flex; padding: 30rpx 0; }
.stat-item { flex: 1; text-align: center; }
.stat-value { display: block; font-size: 44rpx; font-weight: 700; color: #1F2937; margin-bottom: 6rpx; }
.stat-label { font-size: 24rpx; color: #9CA3AF; }
.stat-divider { width: 1rpx; background: #E5E7EB; margin: 8rpx 0; }

.menu-section { margin: 20rpx; }
.menu-list { padding: 4rpx 0; }
.menu-item { display: flex; align-items: center; padding: 24rpx 30rpx; border-bottom: 1rpx solid #F3F4F6; }
.menu-item:last-child { border-bottom: none; }
.menu-icon-wrap { width: 64rpx; height: 64rpx; border-radius: 16rpx; display: flex; align-items: center; justify-content: center; margin-right: 24rpx; }
.menu-icon-text { font-size: 22rpx; font-weight: 700; }
.menu-content { flex: 1; display: flex; flex-direction: column; }
.menu-title { font-size: 30rpx; color: #1F2937; margin-bottom: 4rpx; }
.menu-desc { font-size: 24rpx; color: #9CA3AF; }
.text-success { color: #10B981 !important; }
.text-tertiary { color: #9CA3AF !important; }
.menu-arrow { font-size: 32rpx; color: #9CA3AF; }

.footer { text-align: center; padding: 40rpx 0 20rpx; }
.footer-text { display: block; font-size: 24rpx; color: #9CA3AF; margin-bottom: 8rpx; }
.footer-version { font-size: 22rpx; color: #9CA3AF; }
.tabbar-placeholder { height: 120rpx; }

/* 主题选择弹窗 */
.theme-mask {
	position: fixed; top: 0; left: 0; right: 0; bottom: 0;
	background: rgba(0, 0, 0, 0.5);
	z-index: 1000;
}
.theme-modal {
	position: fixed; bottom: 0; left: 0; right: 0;
	background: #FFFFFF;
	border-radius: 32rpx 32rpx 0 0;
	z-index: 1001;
	transform: translateY(100%);
	transition: transform 300ms ease;
	padding-bottom: env(safe-area-inset-bottom);
}
.theme-modal.show { transform: translateY(0); }
.theme-modal-header {
	display: flex; justify-content: space-between; align-items: center;
	padding: 32rpx 36rpx 20rpx;
	border-bottom: 1rpx solid #F3F4F6;
}
.theme-modal-title { font-size: 32rpx; font-weight: 600; color: #1F2937; }
.theme-modal-close { font-size: 36rpx; color: #9CA3AF; padding: 8rpx 16rpx; }
.theme-options { padding: 16rpx 36rpx 32rpx; }
.theme-option {
	display: flex; align-items: center;
	padding: 24rpx 0;
	border-bottom: 1rpx solid #F3F4F6;
}
.theme-option:last-child { border-bottom: none; }
.theme-option.active { background: rgba(249, 115, 22, 0.04); border-radius: 16rpx; padding: 24rpx 16rpx; }
.theme-preview {
	width: 80rpx; height: 80rpx;
	border-radius: 16rpx;
	margin-right: 24rpx;
	border: 2rpx solid #E5E7EB;
	display: flex; align-items: center; justify-content: center;
}
.preview-dot { width: 24rpx; height: 24rpx; border-radius: 50%; }
.theme-option-info { flex: 1; }
.theme-option-name { display: block; font-size: 30rpx; font-weight: 500; color: #1F2937; margin-bottom: 4rpx; }
.theme-option-desc { font-size: 24rpx; color: #9CA3AF; }
.theme-check {
	width: 36rpx; height: 36rpx;
	border-radius: 50%;
	background: #F97316;
	border: 4rpx solid #fff;
	box-shadow: 0 0 0 2rpx #F97316;
}

</style>
