import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'
import path from 'path'

export default defineConfig(({ mode }) => {
  // 从 .env 文件读取后端IP，改了.env就不用改这里了
  const env = loadEnv(mode, process.cwd(), '')
  const backendHost = env.VITE_BACKEND_HOST || 'localhost'
  
  return {
    plugins: [
      react(),
      // PWA：域名 https 访问时可安装到主屏；内网 http 下 SW 不注册，自动降级为普通网页
      VitePWA({
        registerType: 'autoUpdate',
        includeAssets: ['favicon.svg', 'apple-touch-icon.png'],
        manifest: {
          name: '化工车间安全巡检系统',
          short_name: '安全巡检',
          description: '基于 WISE-IoT 平台的化工车间安全巡检系统',
          lang: 'zh-CN',
          theme_color: '#1a365d',
          background_color: '#f0f5ff',
          display: 'standalone',
          start_url: '/',
          icons: [
            { src: '/pwa-192.png', sizes: '192x192', type: 'image/png' },
            { src: '/pwa-512.png', sizes: '512x512', type: 'image/png' },
            { src: '/pwa-512-maskable.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
          ],
        },
        workbox: {
          // API 与 WebSocket 路径永不回退到 index.html
          navigateFallbackDenylist: [/^\/api\//],
          globPatterns: ['**/*.{js,css,html,svg,png,ico}'],
          maximumFileSizeToCacheInBytes: 4 * 1024 * 1024,
        },
      }),
    ],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, './src'),
      },
    },
    server: {
      port: 3000,
      // 允许通过 Cloudflare Tunnel 的域名访问（Vite 主机白名单）
      allowedHosts: ['lab.chegjiaxi.xyz', '.chegjiaxi.xyz'],
      proxy: {
        '/api': {
          target: `http://${backendHost}:8000`,
          changeOrigin: true,
          ws: true,
        },
      },
    },
  }
})
