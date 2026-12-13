import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig(({ command }) => ({
    // Built assets are served by FastAPI from /build. In dev the page is served
    // by FastAPI on :8000 while Vite serves modules from :5173, so keep base '/'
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
        origin: 'http://localhost:5173',
        cors: true
    },
    build: {
        outDir: '../calls_web/static/build',
        emptyOutDir: true,
        manifest: 'manifest.json'
    }
}))
