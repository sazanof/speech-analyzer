import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

// FastAPI отдаёт страницу на :APP_PORT (по умолчанию 8000), модули — Vite на :5173. `server.origin`
// нужен, чтобы url() в CSS (шрифты, картинки) и HMR указывали на Vite, а не
// на бэкенд. Переопределяется через VITE_DEV_ORIGIN при доступе по LAN.
const devOrigin = process.env.VITE_DEV_ORIGIN || 'http://localhost:5173'

export default defineConfig(({ command }) => ({
    // Built assets are served by FastAPI from /build. In dev the page is served
    // by FastAPI on APP_PORT (default 8000) while Vite serves modules from :5173, so keep base '/'
    // and make asset URLs absolute to the Vite origin.
    base: command === 'build' ? '/build/' : '/',
    plugins: [vue()],
    resolve: {
        alias: {
            '@': fileURLToPath(new URL('./resources/js', import.meta.url))
        }
    },
    server: {
        host: '0.0.0.0',
        port: 5173,
        strictPort: true,
        origin: devOrigin,
        cors: true,
        // Разрешаем открывать UI по IP/имени хоста, а не только по localhost.
        allowedHosts: true,
        // HMR-сокет: хост берём из адреса страницы (location), порт фиксируем.
        hmr: {
            port: 5173,
            clientPort: 5173
        }
    },
    build: {
        outDir: '../calls_web/static/build',
        emptyOutDir: true,
        manifest: 'manifest.json'
    }
}))
