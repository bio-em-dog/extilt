import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    host: '0.0.0.0',
    port: parseInt(process.env.EXTILT_FRONTEND_PORT || '6869'),
    proxy: {
      '/api': {
        target: `http://localhost:${process.env.EXTILT_BACKEND_PORT || '6868'}`,
        changeOrigin: true,
      },
    },
  },
})
