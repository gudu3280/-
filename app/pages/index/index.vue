<template>
	<view class="page">
		<!-- 顶部 Hero 区域 -->
		<view class="hero-section anim-fade-up">
			<view class="hero-bg"></view>
			<view class="hero-content">
				<view class="hero-status">
					<view class="status-dot" :class="isOnline ? 'online' : 'offline'"></view>
					<text class="status-text">{{ isOnline ? '系统运行中' : '系统离线' }}</text>
				</view>
				<text class="hero-title">AIoT 危险行为感知</text>
				<text class="hero-subtitle">实时监控 · 智能预警</text>
			</view>
		</view>
		
		<!-- 统计数据卡片 -->
		<view class="stats-section">
			<view class="stats-grid">
				<view class="stat-card anim-fade-up delay-1 g-tap-feedback" @click="viewAlarms">
					<view class="stat-icon-wrap g-gradient-primary">
						<text class="stat-icon-text">T</text>
					</view>
					<text class="stat-value">{{ animatedTotal }}</text>
					<text class="stat-label">累计检测</text>
				</view>
				<view class="stat-card anim-fade-up delay-2 g-tap-feedback" @click="viewAlarms">
					<view class="stat-icon-wrap g-gradient-danger">
						<text class="stat-icon-text">D</text>
					</view>
					<text class="stat-value">{{ animatedDanger }}</text>
					<text class="stat-label">危险检测</text>
				</view>
				<view class="stat-card anim-fade-up delay-3 g-tap-feedback">
					<view class="stat-icon-wrap g-gradient-success">
						<text class="stat-icon-text">S</text>
					</view>
					<text class="stat-value">{{ animatedSafe }}</text>
					<text class="stat-label">安全检测</text>
				</view>
			</view>
		</view>
		
		<!-- 类别统计 -->
		<view class="category-section" v-if="categoryList.length > 0">
			<text class="g-section-title">类别统计</text>
			<view class="g-card category-list">
				<view 
					class="category-item anim-slide-left g-tap-feedback" 
					v-for="(cat, index) in categoryList" 
					:key="cat.name"
					:style="{ animationDelay: (index * 40) + 'ms' }"
				>
					<view class="cat-left">
						<view class="cat-dot" :style="{ background: cat.color }"></view>
						<text class="cat-name">{{ cat.name }}</text>
					</view>
					<view class="cat-right">
						<text class="cat-count">{{ cat.count }}</text>
						<text class="cat-arrow">›</text>
					</view>
				</view>
			</view>
		</view>
		
		<!-- 快捷入口 -->
		<view class="quick-section">
			<text class="g-section-title">快捷入口</text>
			<view class="quick-card g-gradient-primary g-tap-feedback anim-fade-up delay-3" @click="viewAlarms">
				<view class="quick-left">
					<view class="quick-icon-wrap">
						<text class="quick-icon-text">AL</text>
					</view>
					<view class="quick-info">
						<text class="quick-title">告警记录</text>
						<text class="quick-desc">查看历史告警信息</text>
					</view>
				</view>
				<text class="quick-arrow">›</text>
			</view>
		</view>
		
		<view class="tabbar-placeholder"></view>
		<custom-tabbar :current="0" />
	</view>
</template>

<script>
import { getTotalStats } from '@/utils/api.js'
import CustomTabbar from '@/components/custom-tabbar/custom-tabbar.vue'

export default {
	components: { CustomTabbar },
	data() {
		return {
			autoRefreshTimer: null,
			refreshInterval: 3000,
			isOnline: false,
			animatedTotal: 0,
			animatedDanger: 0,
			animatedSafe: 0,
			stats: {
				total: 0,
				danger: 0,
				safe: 0,
				categories: {}
			},
			categoryColors: {
				'flame': '#EF4444',
				'flipflop': '#F59E0B',
				'multimeter': '#3B82F6',
				'longnosepliers': '#8B5CF6',
				'screwdriver': '#EC4899',
				'wirestripper': '#06B6D4',
				'fall': '#F97316',
				'smoking': '#DC2626',
				'smoke': '#B91C1C',
				'head': '#64748B',
				'helmet': '#10B981',
				// 旧 yolov13n 类名，保留以正确显示历史统计数据
				'fallen': '#F97316',
				'safetyhelmet': '#10B981'
			},
			categoryMap: {
				'flame': '火焰',
				'flipflop': '拖鞋',
				'multimeter': '万用表',
				'longnosepliers': '尖嘴钳',
				'screwdriver': '螺丝刀',
				'wirestripper': '剥线钳',
				'fall': '跌倒',
				'smoking': '吸烟',
				'smoke': '烟雾',
				'head': '头部',
				'helmet': '安全帽',
				// 旧 yolov13n 类名，保留以正确显示历史统计数据
				'fallen': '跌倒',
				'safetyhelmet': '安全帽'
			}
		}
	},
	computed: {
		categoryList() {
			return Object.entries(this.stats.categories || {}).map(([key, count]) => ({
				name: this.categoryMap[key] || key,
				count,
				color: this.categoryColors[key] || '#A0AEC0'
			})).sort((a, b) => b.count - a.count)
		}
	},
	onLoad() {
		this.loadStats()
		this.startAutoRefresh()
	},
	onShow() {
		this.loadStats()
		this.startAutoRefresh()
	},
	onHide() {
		this.stopAutoRefresh()
	},
	onUnload() {
		this.stopAutoRefresh()
	},
	onPullDownRefresh() {
		this.loadStats().then(() => uni.stopPullDownRefresh())
	},
	methods: {
		async loadStats() {
			try {
				const data = await getTotalStats()
				this.isOnline = true
				this.animateNumber('animatedTotal', this.stats.total, data.total || 0)
				this.animateNumber('animatedDanger', this.stats.danger, data.danger || 0)
				this.animateNumber('animatedSafe', this.stats.safe, data.safe || 0)
				this.stats = {
					total: data.total || 0,
					danger: data.danger || 0,
					safe: data.safe || 0,
					categories: data.categories || {}
				}
			} catch (e) {
				this.isOnline = false
				console.error('获取统计数据失败:', e)
			}
		},
		animateNumber(field, from, to) {
			if (from === to) return
			const duration = 600
			const steps = 20
			const stepValue = (to - from) / steps
			let current = from
			const timer = setInterval(() => {
				current += stepValue
				if ((stepValue > 0 && current >= to) || (stepValue < 0 && current <= to)) {
					this[field] = to
					clearInterval(timer)
				} else {
					this[field] = Math.round(current)
				}
			}, duration / steps)
		},
		viewAlarms() {
			uni.navigateTo({ url: '/pages/alarm/alarm' })
		},
		startAutoRefresh() {
			this.stopAutoRefresh()
			this.autoRefreshTimer = setInterval(() => {
				this.loadStats()
			}, this.refreshInterval)
		},
		stopAutoRefresh() {
			if (this.autoRefreshTimer) {
				clearInterval(this.autoRefreshTimer)
				this.autoRefreshTimer = null
			}
		}
	}
}
</script>

<style scoped>
.page {
	min-height: 100vh;
	background: #FAFAFA;
	padding-bottom: 20rpx;
}

/* Hero 区域 */
.hero-section {
	position: relative;
	margin: 20rpx;
	border-radius: 32rpx;
	overflow: hidden;
}

.hero-bg {
	position: absolute;
	top: 0; left: 0; right: 0; bottom: 0;
	background: linear-gradient(135deg, #EA580C 0%, #F97316 50%, #FB923C 100%);
}

.hero-content {
	position: relative;
	z-index: 1;
	padding: 50rpx 36rpx;
}

.hero-status {
	display: flex;
	align-items: center;
	margin-bottom: 20rpx;
}

.status-dot {
	width: 16rpx;
	height: 16rpx;
	border-radius: 50%;
	margin-right: 12rpx;
}

.status-dot.online {
	background: #10B981;
	box-shadow: 0 0 12rpx #10B981;
	animation: pulse 2s ease infinite;
}

.status-dot.offline {
	background: #EF4444;
}

.status-text {
	font-size: 24rpx;
	color: rgba(255, 255, 255, 0.85);
}

.hero-title {
	display: block;
	font-size: 44rpx;
	font-weight: 700;
	color: #fff;
	letter-spacing: 2rpx;
	margin-bottom: 12rpx;
}

.hero-subtitle {
	display: block;
	font-size: 26rpx;
	color: rgba(255, 255, 255, 0.6);
	letter-spacing: 4rpx;
}

/* 统计卡片 */
.stats-section {
	margin: 0 20rpx 20rpx;
}

.stats-grid {
	display: flex;
	gap: 20rpx;
}

.stat-card {
	flex: 1;
	background: #FFFFFF;
	border-radius: 24rpx;
	padding: 28rpx 16rpx;
	display: flex;
	flex-direction: column;
	align-items: center;
	box-shadow: 0 8rpx 24rpx rgba(249, 115, 22, 0.08);
}

.stat-icon-wrap {
	width: 64rpx;
	height: 64rpx;
	border-radius: 16rpx;
	display: flex;
	align-items: center;
	justify-content: center;
	margin-bottom: 16rpx;
}

.stat-icon-text {
	font-size: 28rpx;
	font-weight: 700;
	color: #fff;
}

.stat-value {
	font-size: 48rpx;
	font-weight: 700;
	color: #1F2937;
	margin-bottom: 6rpx;
	animation: countUp 400ms ease;
}

.stat-label {
	font-size: 22rpx;
	color: #9CA3AF;
}

/* 类别统计 */
.category-section {
	margin: 20rpx;
}

.category-list {
	padding: 8rpx 0;
}

.category-item {
	display: flex;
	align-items: center;
	justify-content: space-between;
	padding: 24rpx 30rpx;
	border-bottom: 1rpx solid #F3F4F6;
	opacity: 0;
	animation: slideInLeft 300ms ease forwards;
}

.category-item:last-child {
	border-bottom: none;
}

.cat-left {
	display: flex;
	align-items: center;
}

.cat-dot {
	width: 12rpx;
	height: 12rpx;
	border-radius: 50%;
	margin-right: 16rpx;
}

.cat-name {
	font-size: 28rpx;
	color: #1F2937;
}

.cat-right {
	display: flex;
	align-items: center;
}

.cat-count {
	font-size: 32rpx;
	font-weight: 700;
	color: #F97316;
	margin-right: 8rpx;
}

.cat-arrow {
	font-size: 32rpx;
	color: #9CA3AF;
}

/* 快捷入口 */
.quick-section {
	margin: 20rpx;
}

.quick-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	border-radius: 24rpx;
	padding: 32rpx;
	box-shadow: 0 8rpx 24rpx rgba(249, 115, 22, 0.12);
	opacity: 0;
	animation: fadeInUp 400ms ease forwards;
}

.quick-left {
	display: flex;
	align-items: center;
}

.quick-icon-wrap {
	width: 72rpx;
	height: 72rpx;
	background: rgba(255, 255, 255, 0.2);
	border-radius: 16rpx;
	display: flex;
	align-items: center;
	justify-content: center;
	margin-right: 24rpx;
}

.quick-icon-text {
	font-size: 24rpx;
	font-weight: 700;
	color: rgba(255, 255, 255, 0.9);
	letter-spacing: 1rpx;
}

.quick-info {
	display: flex;
	flex-direction: column;
}

.quick-title {
	font-size: 32rpx;
	font-weight: 600;
	color: #fff;
	margin-bottom: 6rpx;
}

.quick-desc {
	font-size: 24rpx;
	color: rgba(255, 255, 255, 0.75);
}

.quick-arrow {
	font-size: 40rpx;
	color: rgba(255, 255, 255, 0.5);
}

.tabbar-placeholder { height: 120rpx; }
</style>
