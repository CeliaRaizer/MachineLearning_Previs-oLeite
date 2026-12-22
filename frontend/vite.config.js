import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Em desenvolvimento o Vite encaminha /api e /fotos para o backend.
const backend = process.env.VITE_BACKEND || 'http://localhost:8000'
export default defineConfig({
  plugins: [react()],
  server: { host: true, port: 5173, proxy: { '/api': backend, '/fotos': backend } },
})
