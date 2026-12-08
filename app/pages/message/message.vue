<template>
	<view class="page">
		<!-- 顶部操作栏 -->
		<view class="header-actions anim-fade-up">
			<view class="action-btn g-tap-feedback" @click="refreshMessages">
				<text class="action-text">刷新</text>
			</view>
			<view class="action-btn g-tap-feedback" @click="clearAllRead">
				<text class="action-text">全部已读</text>
			</view>
		</view>
		
		<!-- 消息统计 -->
		<view class="stats-card anim-fade-up delay-1">
			<view class="hero-bg g-gradient-primary"></view>
			<view class="stats-content">
				<view class="stat-item">
					<text class="stat-value">{{ totalCount }}</text>
					<text class="stat-label">消息总数</text>
				</view>
				<view class="stat-divider"></view>
				<view class="stat-item">
					<text class="stat-value unread">{{ unreadCount }}</text>
					<text class="stat-label">未读消息</text>
				</view>
			</view>
		</view>
		
		<!-- 消息列表 -->
		<view class="message-section">
			<text class="g-section-title">报警消息</text>
			<view class="message-list" v-if="messages.length > 0">
				<view 
					class="message-item g-card g-tap-feedback anim-fade-up" 
					v-for="(msg, index) in messages" 
					:key="index" 
					@click="viewDetail(msg)"
					:style="{ animationDelay: (index * 40) + 'ms' }"
				>
					<view class="msg-indicator" :class="getLevelClass(msg.level)"></view>
					<view class="msg-body">
						<view class="msg-header">
							<text class="msg-title">{{ msg.title }}</text>
							<text class="g-tag" :class="getLevelClass(msg.level)">{{ getLevelText(msg.level) }}</text>
						</view>
						<text class="msg-desc">{{ msg.desc }}</text>
						<text class="msg-time">{{ msg.time }}</text>
					</view>
					<view class="msg-badge" v-if="!msg.read"></view>
				</view>
			</view>
			
			<view class="g-empty" v-else>
				<view class="g-empty-icon">
					<text style="font-size: 48rpx; color: #9CA3AF;">M</text>
				</view>
				<text class="g-empty-text">{{ loading ? '加载中...' : '没有新的消息' }}</text>
			</view>
		</view>
		
		<view class="tabbar-placeholder"></view>
		<custom-tabbar :current="1" :unreadCount="unreadCount" />
	</view>
</template>

<script>
import CustomTabbar from '@/components/custom-tabbar/custom-tabbar.vue'
import { getAlarmHistory, getAlarmCount } from '@/utils/api.js'

export default {
	components: { CustomTabbar },
	data() {
		return {
			loading: false,
			messages: [],
			totalCount: 0,
			readIds: new Set()
		}
	},
	computed: {
		unreadCount() { return this.messages.filter(m => !m.read).length }
	},
	onLoad() { this.loadMessages() },
	onShow() { this.loadMessages() },
	onPullDownRefresh() { this.loadMessages().then(() => uni.stopPullDownRefresh()) },
	methods: {
		async loadMessages() {
			this.loading = true
			try {
				const data = await getAlarmHistory(50, 0)
				const records = data.records || []
				const countData = await getAlarmCount()
				this.totalCount = countData.count || 0
				this.messages = records.map(r => this.formatMessage(r))
			} catch (e) {
				console.error('获取消息失败:', e)
			} finally {
				this.loading = false
			}
		},
		formatMessage(record) {
			const map = {
				'flame': '火焰检测', 'flipflop': '拖鞋检测', 'helmet': '安全帽检测',
				'multimeter': '万用表', 'longnosepliers': '尖嘴钳', 'screwdriver': '螺丝刀',
				'wirestripper': '剥线钳', 'fall': '跌倒检测', 'smoking': '吸烟检测',
				'smoke': '烟雾检测', 'head': '头部',
				// 旧 yolov13n 类名，保留以正确显示历史报警记录
				'fallen': '跌倒检测', 'safetyhelmet': '安全帽检测'
			}
			const levelMap = { 'high': 'danger', 'medium': 'warning', 'low': 'info' }
			return {
				id: record.id,
				title: map[record.class_name] || record.class_name_zh || record.class_name,
				desc: `检测到${map[record.class_name] || record.class_name_zh}${record.camera_id ? ' - 摄像头 ' + record.camera_id.slice(0,6) : ''}`,
				time: this.formatTime(record.timestamp),
				level: levelMap[record.alarm_level] || 'info',
				read: this.readIds.has(record.id),
				raw: record
			}
		},
		formatTime(ts) {
			if (!ts) return ''
			const d = new Date(ts)
			return `${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')} ${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`
		},
		getLevelClass(level) {
			return { 'danger': 'g-tag-danger', 'warning': 'g-tag-warning', 'info': 'g-tag-info' }[level] || 'g-tag-info'
		},
		getLevelText(level) {
			return { 'danger': '紧急', 'warning': '重要', 'info': '普通' }[level] || '普通'
		},
		refreshMessages() { this.loadMessages() },
		clearAllRead() {
			this.messages.forEach(m => { this.readIds.add(m.id); m.read = true })
			uni.showToast({ title: '已全部标记为已读', icon: 'success' })
		},
		viewDetail(msg) {
			msg.read = true
			this.readIds.add(msg.id)
			uni.showModal({ title: msg.title, content: msg.desc + '\n\n时间: ' + msg.time, showCancel: false })
		}
	}
}
</script>

<style scoped>
.page { min-height: 100vh; background: #FAFAFA; }

.header-actions { display: flex; justify-content: flex-end; gap: 16rpx; padding: 20rpx 20rpx 0; }
.action-btn { padding: 10rpx 24rpx; border-radius: 20rpx; background: #FFFFFF; box-shadow: 0 2rpx 8rpx rgba(249, 115, 22, 0.04); }
.action-text { font-size: 26rpx; color: #1F2937; font-weight: 500; }

.stats-card { position: relative; margin: 20rpx; border-radius: 32rpx; overflow: hidden; }
.stats-card .hero-bg { position: absolute; top: 0; left: 0; right: 0; bottom: 0; }
.stats-content { position: relative; z-index: 1; display: flex; padding: 36rpx; }
.stat-item { flex: 1; text-align: center; }
.stat-value { display: block; font-size: 52rpx; font-weight: 700; color: #fff; }
.stat-value.unread { color: #F97316; }
.stat-label { font-size: 24rpx; color: rgba(255,255,255,0.7); }
.stat-divider { width: 1rpx; background: rgba(255,255,255,0.2); margin: 8rpx 0; }

.message-section { margin: 20rpx; }
.message-list { display: flex; flex-direction: column; gap: 12rpx; }
.message-item { display: flex; align-items: flex-start; padding: 0; overflow: hidden; opacity: 0; animation: fadeInUp 300ms ease forwards; }
.msg-indicator { width: 6rpx; min-height: 100rpx; flex-shrink: 0; }
.msg-indicator.g-tag-danger { background: #EF4444; }
.msg-indicator.g-tag-warning { background: #F59E0B; }
.msg-indicator.g-tag-info { background: #3B82F6; }
.msg-body { flex: 1; padding: 24rpx; }
.msg-header { display: flex; align-items: center; gap: 12rpx; margin-bottom: 8rpx; }
.msg-title { font-size: 28rpx; font-weight: 600; color: #1F2937; }
.msg-desc { display: block; font-size: 24rpx; color: #6B7280; margin-bottom: 6rpx; }
.msg-time { font-size: 22rpx; color: #9CA3AF; }
.msg-badge { width: 16rpx; height: 16rpx; background: #F97316; border-radius: 50%; margin: 24rpx 24rpx 0 0; }

.tabbar-placeholder { height: 120rpx; }
</style>
