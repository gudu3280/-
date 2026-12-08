<template>
	<view class="splash-page">
		<image class="aiot-bg" src="/static/images/aiot-industry.svg" mode="aspectFill"></image>
		<view class="overlay"></view>
		
		<view class="content">
			<!-- Logo -->
			<view class="logo-section anim-fade-scale">
				<view class="logo-circle">
					<text class="logo-text">AI</text>
				</view>
				<text class="title">AIoT危险行为感知</text>
				<text class="subtitle">AIoT智能互联 · 实时感知</text>
			</view>
			
			<!-- 加载动画 -->
			<view class="loading-section">
				<view class="loading-bar">
					<view class="loading-progress"></view>
				</view>
				<text class="loading-text">正在初始化AI检测引擎...</text>
			</view>
			
			<!-- 底部标签 -->
			<view class="footer">
				<view class="tech-tags">
					<text class="tag">火焰检测</text>
					<text class="tag">行为识别</text>
					<text class="tag">安全着装</text>
				</view>
				<text class="version">v2.0.0</text>
			</view>
		</view>
	</view>
</template>

<script>
export default {
	data() { return {} },
	onLoad() {
		setTimeout(() => {
			uni.switchTab({ url: '/pages/index/index' })
		}, 2500)
	}
}
</script>

<style scoped>
.splash-page {
	position: relative;
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: space-between;
	height: 100vh;
	overflow: hidden;
}

.aiot-bg { position: absolute; top: 0; left: 0; width: 100%; height: 100%; }

.overlay {
	position: absolute; top: 0; left: 0; right: 0; bottom: 0;
	/* 护眼柔和蓝色遮罩，降低透明度减少视觉冲击 */
	background: linear-gradient(180deg, rgba(234, 88, 12, 0.75) 0%, rgba(249, 115, 22, 0.6) 50%, rgba(234, 88, 12, 0.8) 100%);
}

.content { position: relative; z-index: 1; display: flex; flex-direction: column; align-items: center; justify-content: space-between; height: 100%; width: 100%; }

.logo-section { text-align: center; padding-top: 160rpx; }

.logo-circle {
	width: 140rpx; height: 140rpx;
	/* 护眼柔和蓝绿渐变 */
	background: linear-gradient(135deg, #F97316 0%, #FB923C 100%);
	border-radius: 50%;
	display: flex; align-items: center; justify-content: center;
	margin: 0 auto 30rpx;
	box-shadow: 0 8rpx 32rpx rgba(249, 115, 22, 0.25);
}

.logo-text { font-size: 48rpx; font-weight: 700; color: #fff; letter-spacing: 2rpx; }

.title { display: block; font-size: 44rpx; font-weight: 700; color: #fff; margin-bottom: 16rpx; letter-spacing: 4rpx; }

.subtitle { display: block; font-size: 26rpx; color: rgba(255, 255, 255, 0.5); letter-spacing: 4rpx; }

.loading-section { text-align: center; width: 60%; }

.loading-bar { height: 6rpx; background: rgba(255, 255, 255, 0.1); border-radius: 3rpx; overflow: hidden; margin-bottom: 20rpx; }

.loading-progress { height: 100%; width: 0; background: linear-gradient(90deg, #F97316 0%, #FB923C 100%); border-radius: 3rpx; animation: loading 2s ease-in-out forwards; }

@keyframes loading { 0% { width: 0; } 100% { width: 100%; } }

.loading-text { font-size: 24rpx; color: rgba(255, 255, 255, 0.4); }

.footer { text-align: center; padding-bottom: 60rpx; }

.tech-tags { display: flex; gap: 16rpx; margin-bottom: 24rpx; justify-content: center; }

.tag { font-size: 22rpx; color: rgba(255, 255, 255, 0.6); background: rgba(255, 255, 255, 0.08); padding: 8rpx 20rpx; border-radius: 20rpx; }

.version { font-size: 22rpx; color: rgba(255, 255, 255, 0.3); }
</style>
