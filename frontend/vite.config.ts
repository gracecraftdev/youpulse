import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ mode }) => ({
  envPrefix: [],
  define: {
    'import.meta.env.VITE_API_URL': JSON.stringify(loadEnv(mode, process.cwd(), 'VITE_API_URL').VITE_API_URL ?? ''),
  },
  plugins: [react(), tailwindcss()],
  server: { host: 'localhost', port: 5173, strictPort: true },
}))
