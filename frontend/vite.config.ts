import {defineConfig} from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwind()],
  server: {host: 'localhost', proxy: {'/api': process.env.EVENTFLOW_BACKEND || 'http://127.0.0.1:8000', '/docs': process.env.EVENTFLOW_BACKEND || 'http://127.0.0.1:8000', '/openapi.json': process.env.EVENTFLOW_BACKEND || 'http://127.0.0.1:8000'}},
})
