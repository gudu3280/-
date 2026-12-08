/**
 * 主题 Mixin - 为页面注入主题能力
 * 提供 themeName (当前主题名) 和 theme (配色对象) 计算属性
 * 提供 switchTheme 方法切换主题并持久化
 */
import { getTheme, saveTheme, getThemeColors, THEMES } from '@/utils/theme.js'

export default {
	data() {
		return {
			themeName: 'light'
		}
	},
	computed: {
		theme() {
			return getThemeColors(this.themeName)
		}
	},
	methods: {
		initTheme() {
			this.themeName = getTheme()
		},
		switchTheme(name) {
			if (!THEMES[name]) return
			this.themeName = name
			saveTheme(name)
		}
	},
	onShow() {
		this.initTheme()
	}
}
