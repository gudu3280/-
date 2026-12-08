<script>
	export default {
		onLaunch: function() {
			// 获取系统信息设置状态栏
			const sysInfo = uni.getSystemInfoSync()
			uni.setStorageSync('statusBarHeight', sysInfo.statusBarHeight || 20)
		},
		onShow: function() {},
		onHide: function() {}
	}
</script>

<style>
/* ==================== 全局设计系统 ==================== */
/* 配色：暖橙主色调 + 浅灰背景 + 深灰文字 */
/* 设计原则：橙色活力、层次分明、WCAG AA 对比度 */

page {
	background: #FAFAFA;
	color: #1F2937;
	font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", "Microsoft YaHei", sans-serif;
	-webkit-font-smoothing: antialiased;
}

/* ==================== 通用动画工具类 ==================== */

/* 淡入上移 */
@keyframes fadeInUp {
	from { opacity: 0; transform: translateY(30rpx); }
	to { opacity: 1; transform: translateY(0); }
}

/* 淡入缩放 */
@keyframes fadeInScale {
	from { opacity: 0; transform: scale(0.92); }
	to { opacity: 1; transform: scale(1); }
}

/* 从左滑入 */
@keyframes slideInLeft {
	from { opacity: 0; transform: translateX(-40rpx); }
	to { opacity: 1; transform: translateX(0); }
}

/* 脉冲动画 */
@keyframes pulse {
	0%, 100% { opacity: 1; }
	50% { opacity: 0.5; }
}

/* 旋转 */
@keyframes spin {
	from { transform: rotate(0deg); }
	to { transform: rotate(360deg); }
}

/* 弹跳 */
@keyframes bounce {
	0%, 100% { transform: translateY(0); }
	50% { transform: translateY(-10rpx); }
}

/* 数字滚动 */
@keyframes countUp {
	from { opacity: 0; transform: translateY(20rpx); }
	to { opacity: 1; transform: translateY(0); }
}

/* 动画类 */
.anim-fade-up { animation: fadeInUp 400ms ease forwards; }
.anim-fade-scale { animation: fadeInScale 300ms ease forwards; }
.anim-slide-left { animation: slideInLeft 350ms ease forwards; }
.anim-pulse { animation: pulse 2s ease infinite; }
.anim-spin { animation: spin 1s linear infinite; }
.anim-bounce { animation: bounce 1s ease infinite; }

/* 延迟工具类 */
.delay-1 { animation-delay: 50ms; }
.delay-2 { animation-delay: 100ms; }
.delay-3 { animation-delay: 150ms; }
.delay-4 { animation-delay: 200ms; }
.delay-5 { animation-delay: 250ms; }
.delay-6 { animation-delay: 300ms; }

/* ==================== 通用组件样式 ==================== */

/* 卡片 */
.g-card {
	background: #FFFFFF;
	border-radius: 24rpx;
	box-shadow: 0 8rpx 24rpx rgba(61, 90, 128, 0.06);
	overflow: hidden;
}

/* 区块标题 */
.g-section-title {
	font-size: 28rpx;
	font-weight: 600;
	color: #6B7280;
	letter-spacing: 1rpx;
	margin-bottom: 20rpx;
	padding-left: 8rpx;
}

/* 标签 */
.g-tag {
	display: inline-flex;
	align-items: center;
	font-size: 22rpx;
	padding: 4rpx 16rpx;
	border-radius: 20rpx;
	font-weight: 500;
}
.g-tag-danger { background: rgba(239, 68, 68, 0.1); color: #EF4444; }
.g-tag-warning { background: rgba(245, 158, 11, 0.1); color: #F59E0B; }
.g-tag-success { background: rgba(16, 185, 129, 0.1); color: #10B981; }
.g-tag-info { background: rgba(249, 115, 22, 0.1); color: #F97316; }

/* 渐变背景 - 橙色主调 */
.g-gradient-primary { background: linear-gradient(135deg, #F97316 0%, #FB923C 100%); }
.g-gradient-accent { background: linear-gradient(135deg, #F97316 0%, #FDBA74 100%); }
.g-gradient-danger { background: linear-gradient(135deg, #EF4444 0%, #F87171 100%); }
.g-gradient-success { background: linear-gradient(135deg, #10B981 0%, #34D399 100%); }

/* 触摸反馈 */
.g-tap-feedback {
	transition: transform 150ms ease, box-shadow 150ms ease;
}
.g-tap-feedback:active {
	transform: scale(0.97);
}

/* 空状态 */
.g-empty {
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	padding: 80rpx 0;
}
.g-empty-icon {
	width: 120rpx;
	height: 120rpx;
	border-radius: 50%;
	background: #F2F5F7;
	display: flex;
	align-items: center;
	justify-content: center;
	margin-bottom: 24rpx;
}
.g-empty-text {
	font-size: 28rpx;
	color: #9CA3AF;
}

/* ==================== 主题覆盖规则 ==================== */
/* 通过页面根元素 :class="'t-' + themeName" 触发 */
/* 使用 !important 覆盖 scoped 样式 */

/* ---- 深色主题 ---- */
.t-dark { background: #161622 !important; color: #E5E7EB !important; }
.t-dark .g-card { background: #232333 !important; box-shadow: 0 8rpx 24rpx rgba(0,0,0,0.3) !important; }
.t-dark .g-section-title { color: #A1A1B5 !important; }
.t-dark .g-empty-icon { background: #2D2D44 !important; }
.t-dark .g-empty-text { color: #6B6B80 !important; }
.t-dark .stat-card { background: #232333 !important; box-shadow: 0 8rpx 24rpx rgba(0,0,0,0.3) !important; }
.t-dark .stat-value { color: #E5E7EB !important; }
.t-dark .stat-label { color: #6B6B80 !important; }
.t-dark .category-item { border-bottom-color: #2D2D44 !important; }
.t-dark .cat-name { color: #E5E7EB !important; }
.t-dark .cat-arrow { color: #6B6B80 !important; }
.t-dark .alarm-item { background: #232333 !important; }
.t-dark .alarm-type { color: #E5E7EB !important; }
.t-dark .alarm-meta { color: #A1A1B5 !important; }
.t-dark .filter-tab { background: #232333 !important; color: #A1A1B5 !important; }
.t-dark .filter-tab.active { background: #F97316 !important; color: #fff !important; }
.t-dark .msg-item { background: #232333 !important; }
.t-dark .msg-title { color: #E5E7EB !important; }
.t-dark .msg-desc { color: #A1A1B5 !important; }
.t-dark .info-card { background: #232333 !important; }
.t-dark .menu-card { background: #232333 !important; }
.t-dark .menu-title { color: #E5E7EB !important; }
.t-dark .menu-desc { color: #A1A1B5 !important; }
.t-dark .menu-item { border-bottom-color: #2D2D44 !important; }
.t-dark .tool-item { background: #232333 !important; }
.t-dark .tool-name { color: #E5E7EB !important; }
.t-dark .camera-item { background: #232333 !important; }
.t-dark .camera-name { color: #E5E7EB !important; }
.t-dark .refresh-btn { background: #232333 !important; }
.t-dark .action-btn { background: #F97316 !important; }
.t-dark .primary-btn { background: #F97316 !important; }
.t-dark .secondary-btn { background: #232333 !important; color: #E5E7EB !important; border-color: #2D2D44 !important; }
.t-dark .loading-bar-bg { background: #2D2D44 !important; }

/* ---- 暖色主题 ---- */
.t-warm { background: #FFF8F0 !important; color: #4A3728 !important; }
.t-warm .g-card { background: #FFFFFF !important; }
.t-warm .g-section-title { color: #8B7355 !important; }
.t-warm .stat-value { color: #4A3728 !important; }
.t-warm .stat-label { color: #C4A882 !important; }
.t-warm .category-item { border-bottom-color: #FAF0E6 !important; }
.t-warm .cat-name { color: #4A3728 !important; }
.t-warm .cat-arrow { color: #C4A882 !important; }
.t-warm .alarm-type { color: #4A3728 !important; }
.t-warm .alarm-meta { color: #8B7355 !important; }
.t-warm .msg-title { color: #4A3728 !important; }
.t-warm .msg-desc { color: #8B7355 !important; }
.t-warm .menu-title { color: #4A3728 !important; }
.t-warm .menu-desc { color: #8B7355 !important; }
.t-warm .tool-name { color: #4A3728 !important; }
.t-warm .camera-name { color: #4A3728 !important; }

/* ---- 护眼绿主题 ---- */
.t-mint { background: #F0F7F4 !important; color: #1A3C2E !important; }
.t-mint .g-card { background: #FFFFFF !important; }
.t-mint .g-section-title { color: #4A7C5F !important; }
.t-mint .stat-value { color: #1A3C2E !important; }
.t-mint .stat-label { color: #8FBCA5 !important; }
.t-mint .category-item { border-bottom-color: #E0F0E8 !important; }
.t-mint .cat-name { color: #1A3C2E !important; }
.t-mint .cat-arrow { color: #8FBCA5 !important; }
.t-mint .alarm-type { color: #1A3C2E !important; }
.t-mint .alarm-meta { color: #4A7C5F !important; }
.t-mint .msg-title { color: #1A3C2E !important; }
.t-mint .msg-desc { color: #4A7C5F !important; }
.t-mint .menu-title { color: #1A3C2E !important; }
.t-mint .menu-desc { color: #4A7C5F !important; }
.t-mint .tool-name { color: #1A3C2E !important; }
.t-mint .camera-name { color: #1A3C2E !important; }
</style>
