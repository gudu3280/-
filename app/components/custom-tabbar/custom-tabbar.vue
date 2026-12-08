<template>
	<view class="tabbar">
		<view 
			class="tabbar-item g-tap-feedback" 
			v-for="(item, index) in tabs" 
			:key="index"
			:class="{ active: currentIndex === index }"
			@tap="handleTap(index)"
		>
			<view class="tabbar-icon-wrap">
				<image 
					class="tabbar-icon" 
					:src="currentIndex === index ? item.selectedIcon : item.icon" 
					mode="aspectFit" 
				/>
				<view class="tabbar-dot" v-if="index === 1 && unreadCount > 0"></view>
			</view>
			<text class="tabbar-text">{{ item.text }}</text>
			<view class="tabbar-indicator" v-if="currentIndex === index"></view>
		</view>
	</view>
</template>

<script>
export default {
	name: 'CustomTabbar',
	props: {
		current: {
			type: Number,
			default: 0
		},
		unreadCount: {
			type: Number,
			default: 0
		}
	},
	data() {
		return {
			currentIndex: 0,
			tabs: [
				{ 
					pagePath: '/pages/index/index',
					text: '首页',
					icon: '/static/images/home.svg',
					selectedIcon: '/static/images/home-active.svg'
				},
				{ 
					pagePath: '/pages/message/message',
					text: '消息',
					icon: '/static/images/message.svg',
					selectedIcon: '/static/images/message-active.svg'
				},
				{ 
					pagePath: '/pages/my/my',
					text: '我的',
					icon: '/static/images/user.svg',
					selectedIcon: '/static/images/user-active.svg'
				}
			]
		}
	},
	watch: {
		current: {
			immediate: true,
			handler(val) {
				this.currentIndex = val
			}
		}
	},
	methods: {
		handleTap(index) {
			if (this.currentIndex === index) return
			this.currentIndex = index
			// 触觉反馈
			if (uni.vibrateShort) uni.vibrateShort({ type: 'light' })
			uni.switchTab({
				url: this.tabs[index].pagePath
			})
		}
	}
}
</script>

<style scoped>
.tabbar {
	position: fixed;
	bottom: 0;
	left: 0;
	right: 0;
	display: flex;
	background: rgba(255, 255, 255, 0.95);
	backdrop-filter: blur(20px);
	-webkit-backdrop-filter: blur(20px);
	border-top: 1rpx solid #E8ECEF;
	padding-bottom: env(safe-area-inset-bottom);
	padding-top: 8rpx;
	z-index: 999;
	box-shadow: 0 -4rpx 20rpx rgba(61, 90, 128, 0.04);
}

.tabbar-item {
	flex: 1;
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	padding: 10rpx 0 8rpx;
	position: relative;
	transition: all 200ms ease;
}

.tabbar-icon-wrap {
	position: relative;
	width: 48rpx;
	height: 48rpx;
	display: flex;
	align-items: center;
	justify-content: center;
	transition: transform 250ms cubic-bezier(0.34, 1.56, 0.64, 1);
}

.tabbar-item.active .tabbar-icon-wrap {
	transform: translateY(-4rpx) scale(1.15);
}

.tabbar-icon {
	width: 44rpx;
	height: 44rpx;
	opacity: 0.5;
	transition: opacity 200ms ease;
}

.tabbar-item.active .tabbar-icon {
	opacity: 1;
}

.tabbar-dot {
	position: absolute;
	top: 0;
	right: 0;
	width: 16rpx;
	height: 16rpx;
	background: #F97316;
	border-radius: 50%;
	border: 3rpx solid #fff;
	animation: pulse 2s ease infinite;
}

@keyframes pulse {
	0%, 100% { opacity: 1; transform: scale(1); }
	50% { opacity: 0.7; transform: scale(1.1); }
}

.tabbar-text {
	font-size: 20rpx;
	color: #A0AEC0;
	margin-top: 6rpx;
	transition: color 200ms ease, font-weight 200ms ease;
}

.tabbar-item.active .tabbar-text {
	color: #1F2937;
	font-weight: 600;
}

.tabbar-indicator {
	position: absolute;
	top: 0;
	left: 50%;
	transform: translateX(-50%);
	width: 40rpx;
	height: 6rpx;
	background: #F97316;
	border-radius: 0 0 6rpx 6rpx;
	animation: indicatorSlide 300ms ease;
}

@keyframes indicatorSlide {
	from { width: 0; opacity: 0; }
	to { width: 40rpx; opacity: 1; }
}
</style>
