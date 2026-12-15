import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      // Dev proxy – forwards to the backend container / local Flask
      '/api': {
        target: 'http://localhost:18000',
        changeOrigin: true,
      },
      '/health': {
        target: 'http://localhost:18000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
})
