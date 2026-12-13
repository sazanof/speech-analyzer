import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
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
        // FastAPI serves the page on :8000 and loads modules from Vite :5173.
        cors: true
    },
    build: {
        outDir: '../calls_web/static/build',
        emptyOutDir: true,
        manifest: 'manifest.json'
    }
})
