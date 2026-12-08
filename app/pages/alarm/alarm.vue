<template>
	<view class="page" :class="'t-' + themeName">
		<!-- 顶部统计 -->
		<view class="hero-section anim-fade-up">
			<view class="hero-bg g-gradient-danger"></view>
			<view class="hero-content">
				<text class="hero-count">{{ totalCount }}</text>
				<text class="hero-label">告警总数</text>
			</view>
		</view>
		
		<!-- 筛选标签 -->
		<view class="filter-bar anim-fade-up delay-1">
			<view 
				class="filter-tab g-tap-feedback" 
				v-for="tab in filterTabs" 
				:key="tab.value"
				:class="{ active: currentFilter === tab.value }"
				@click="setFilter(tab.value)"
			>
				<text>{{ tab.label }}</text>
			</view>
		</view>
		
		<!-- 告警列表 -->
		<view class="alarm-section">
			<view class="alarm-list" v-if="filteredAlarms.length > 0">
				<view 
					class="alarm-item g-card anim-fade-up g-tap-feedback" 
					v-for="(alarm, index) in filteredAlarms" 
					:key="index"
					:style="{ animationDelay: (index * 50) + 'ms' }"
					@click="viewDetail(alarm)"
				>
					<view class="alarm-bar" :class="getLevelClass(alarm.level)"></view>
					<view class="alarm-body">
						<view class="alarm-header">
							<text class="alarm-type">{{ getCategoryName(alarm.class_name) }}</text>
							<text class="g-tag" :class="getLevelClass(alarm.level)">{{ getLevelText(alarm.level) }}</text>
						</view>
						<view class="alarm-meta">
							<text class="alarm-time">{{ formatTime(alarm.timestamp) }}</text>
							<text class="alarm-conf" v-if="alarm.confidence">{{ (alarm.confidence * 100).toFixed(1) }}%</text>
						</view>
					</view>
					<text class="alarm-arrow">›</text>
				</view>
			</view>
			
			<view class="g-empty" v-else>
				<view class="g-empty-icon">
					<text style="font-size: 48rpx; color: #9CA3AF;">!</text>
				</view>
				<text class="g-empty-text">{{ loading ? '加载中...' : '暂无告警记录' }}</text>
			</view>
		</view>
		
		<!-- 加载更多 -->
		<view class="load-more g-tap-feedback" v-if="hasMore" @click="loadMore">
			<text>{{ loading ? '加载中...' : '加载更多' }}</text>
		</view>
		
		<view class="bottom-placeholder"></view>
	</view>
</template>

<script>
import { getAlarmHistory, getAlarmCount } from '@/utils/api.js'
import themeMixin from '@/mixins/theme.js'

export default {
	mixins: [themeMixin],
	data() {
		return {
			alarms: [],
			totalCount: 0,
			offset: 0,
			limit: 20,
			hasMore: true,
			loading: false,
			currentFilter: 'all',
			filterTabs: [
				{ label: '全部', value: 'all' },
				{ label: '紧急', value: 'high' },
				{ label: '重要', value: 'medium' },
				{ label: '普通', value: 'low' }
			],
			categoryMap: {
				'flame': '火焰', 'flipflop': '拖鞋', 'safetyhelmet': '安全帽',
				'multimeter': '万用表', 'longnosepliers': '尖嘴钳', 'screwdriver': '螺丝刀',
				'wirestripper': '剥线钳', 'fallen': '跌倒', 'smoking': '吸烟'
			}
		}
	},
	computed: {
		filteredAlarms() {
			if (this.currentFilter === 'all') return this.alarms
			return this.alarms.filter(a => a.alarm_level === this.currentFilter)
		}
	},
	onLoad() {
		this.loadAlarms()
		this.loadCount()
	},
	onPullDownRefresh() {
		this.offset = 0
		this.hasMore = true
		this.loadAlarms().then(() => uni.stopPullDownRefresh())
	},
	methods: {
		async loadAlarms() {
			if (this.loading) return
			this.loading = true
			try {
				const data = await getAlarmHistory(this.limit, this.offset)
				if (this.offset === 0) {
					this.alarms = data.records || []
				} else {
					this.alarms = [...this.alarms, ...(data.records || [])]
				}
				this.hasMore = this.alarms.length < (data.total || 0)
			} catch (e) {
				console.error('获取告警记录失败:', e)
				uni.showToast({ title: '获取告警记录失败', icon: 'none' })
			} finally {
				this.loading = false
			}
		},
		async loadCount() {
			try {
				const data = await getAlarmCount()
				this.totalCount = data.count || 0
			} catch (e) {
				console.error('获取告警数量失败:', e)
			}
		},
		loadMore() {
			if (this.loading || !this.hasMore) return
			this.offset += this.limit
			this.loadAlarms()
		},
		setFilter(value) {
			this.currentFilter = value
		},
		viewDetail(alarm) {
			uni.showModal({
				title: this.getCategoryName(alarm.class_name),
				content: `级别: ${this.getLevelText(alarm.level)}\n时间: ${this.formatTime(alarm.timestamp)}\n置信度: ${alarm.confidence ? (alarm.confidence * 100).toFixed(1) + '%' : 'N/A'}\n摄像头: ${alarm.camera_id || 'N/A'}`,
				showCancel: false
			})
		},
		getCategoryName(key) { return this.categoryMap[key] || key },
		getLevelClass(level) {
			return { 'high': 'g-tag-danger', 'medium': 'g-tag-warning', 'low': 'g-tag-info' }[level] || 'g-tag-info'
		},
		getLevelText(level) {
			return { 'high': '紧急', 'medium': '重要', 'low': '普通' }[level] || '普通'
		},
		formatTime(timestamp) {
			if (!timestamp) return ''
			const d = new Date(timestamp)
			return `${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')} ${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`
		}
	}
}
</script>

<style scoped>
.page { min-height: 100vh; background: #FAFAFA; }

.hero-section { position: relative; margin: 20rpx; border-radius: 32rpx; overflow: hidden; }
.hero-bg { position: absolute; top: 0; left: 0; right: 0; bottom: 0; }
.hero-content { position: relative; z-index: 1; padding: 48rpx; text-align: center; }
.hero-count { display: block; font-size: 80rpx; font-weight: 700; color: #fff; }
.hero-label { display: block; font-size: 28rpx; color: rgba(255,255,255,0.8); margin-top: 8rpx; }

.filter-bar { display: flex; padding: 0 20rpx; gap: 12rpx; margin-bottom: 20rpx; }
.filter-tab { padding: 12rpx 28rpx; border-radius: 20rpx; background: #FFFFFF; box-shadow: 0 2rpx 8rpx rgba(249, 115, 22, 0.04); }
.filter-tab text { font-size: 26rpx; color: #6B7280; }
.filter-tab.active { background: #1F2937; }
.filter-tab.active text { color: #fff; font-weight: 600; }

.alarm-section { margin: 0 20rpx; }
.alarm-list { display: flex; flex-direction: column; gap: 16rpx; }
.alarm-item { display: flex; align-items: center; padding: 0; overflow: hidden; opacity: 0; animation: fadeInUp 350ms ease forwards; }
.alarm-bar { width: 8rpx; height: 100%; min-height: 100rpx; flex-shrink: 0; }
.alarm-bar.g-tag-danger { background: #EF4444; }
.alarm-bar.g-tag-warning { background: #F59E0B; }
.alarm-bar.g-tag-info { background: #3B82F6; }
.alarm-body { flex: 1; padding: 24rpx; }
.alarm-header { display: flex; align-items: center; gap: 12rpx; margin-bottom: 10rpx; }
.alarm-type { font-size: 30rpx; font-weight: 600; color: #1F2937; }
.alarm-meta { display: flex; align-items: center; gap: 20rpx; }
.alarm-time { font-size: 24rpx; color: #9CA3AF; }
.alarm-conf { font-size: 24rpx; color: #6B7280; font-weight: 500; }
.alarm-arrow { font-size: 36rpx; color: #9CA3AF; padding-right: 24rpx; }

.load-more { text-align: center; padding: 30rpx; }
.load-more text { font-size: 28rpx; color: #F97316; }
.bottom-placeholder { height: 40rpx; }
</style>
