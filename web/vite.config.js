import { defineConfig } from 'vite'
import { resolve } from 'node:path'

// 多页应用（MPA）：一个 HTML 一个入口，URL 结构保持不变
const pages = ['index', 'chat', 'me', 'login', 'console', 'console-denied', 'admin']

/**
 * 开发期把 /chat 这类无扩展名路径重写到 /chat.html，
 * 保证 dev 与生产（FastAPI 托管 dist）的 URL 完全一致。
 * /api 由 proxy 先行拦截，不会走到这里。
 */
function cleanUrls() {
  return {
    name: 'wtt-clean-urls',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const [path, query] = (req.url || '').split('?')
        const isPage =
          path !== '/' &&
          !path.includes('.') &&
          !path.startsWith('/api') &&
          !path.startsWith('/@') &&
          !path.startsWith('/node_modules')
        if (isPage) {
          req.url = `${path}.html${query ? '?' + query : ''}`
        }
        next()
      })
    },
  }
}

export default defineConfig({
  root: __dirname,
  publicDir: 'public',
  plugins: [cleanUrls()],
  server: {
    port: 5173,
    // 后端地址，可用环境变量覆盖（如 WTT_API=http://127.0.0.1:8101）
    proxy: {
      '/api': {
        target: process.env.WTT_API || 'http://127.0.0.1:8100',
        changeOrigin: false,   // 保持 Host，cookie 域一致
        ws: false,
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    rollupOptions: {
      input: Object.fromEntries(
        pages.map((p) => [
          p,
          resolve(__dirname, p === 'index' ? 'index.html' : `${p}.html`),
        ])
      ),
    },
  },
})
