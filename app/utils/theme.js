/**
 * 主题系统 - 定义所有配色方案
 * 每个主题包含完整的色彩变量集
 */

export const THEMES = {
	light: {
		name: '浅色',
		desc: '清爽明亮',
		bg: '#FAFAFA',
		surface: '#FFFFFF',
		surfaceAlt: '#F9FAFB',
		text: '#1F2937',
		textSecondary: '#6B7280',
		textTertiary: '#9CA3AF',
		border: '#E5E7EB',
		borderLight: '#F3F4F6',
		shadow: 'rgba(249, 115, 22, 0.08)',
		shadowCard: 'rgba(0, 0, 0, 0.06)',
	},
	dark: {
		name: '深色',
		desc: '夜间护眼',
		bg: '#161622',
		surface: '#232333',
		surfaceAlt: '#1E1E2E',
		text: '#E5E7EB',
		textSecondary: '#A1A1B5',
		textTertiary: '#6B6B80',
		border: '#2D2D44',
		borderLight: '#252538',
		shadow: 'rgba(0, 0, 0, 0.4)',
		shadowCard: 'rgba(0, 0, 0, 0.3)',
	},
	warm: {
		name: '暖色',
		desc: '米黄护眼',
		bg: '#FFF8F0',
		surface: '#FFFFFF',
		surfaceAlt: '#FFF5EB',
		text: '#4A3728',
		textSecondary: '#8B7355',
		textTertiary: '#C4A882',
		border: '#F0E0D0',
		borderLight: '#FAF0E6',
		shadow: 'rgba(180, 120, 60, 0.08)',
		shadowCard: 'rgba(180, 120, 60, 0.06)',
	},
	mint: {
		name: '护眼绿',
		desc: '自然舒适',
		bg: '#F0F7F4',
		surface: '#FFFFFF',
		surfaceAlt: '#E8F5EE',
		text: '#1A3C2E',
		textSecondary: '#4A7C5F',
		textTertiary: '#8FBCA5',
		border: '#D0E8DB',
		borderLight: '#E0F0E8',
		shadow: 'rgba(30, 100, 60, 0.08)',
		shadowCard: 'rgba(30, 100, 60, 0.06)',
	},
}

export const THEME_LIST = Object.keys(THEMES).map(key => ({
	key,
	name: THEMES[key].name,
	desc: THEMES[key].desc,
}))

const STORAGE_KEY = 'app_theme'

/**
 * 获取当前主题
 */
export function getTheme() {
	try {
		return uni.getStorageSync(STORAGE_KEY) || 'light'
	} catch (e) {
		return 'light'
	}
}

/**
 * 保存主题偏好
 */
export function saveTheme(themeKey) {
	try {
		uni.setStorageSync(STORAGE_KEY, themeKey)
	} catch (e) {
		console.error('保存主题失败:', e)
	}
}

/**
 * 获取主题配色对象
 */
export function getThemeColors(themeKey) {
	return THEMES[themeKey] || THEMES.light
}
