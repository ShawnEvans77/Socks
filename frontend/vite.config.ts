import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The build goes into web/dist, which Flask serves and git keeps, so running
// Socks needs only Python. `npm run dev` talks to a Socks already on port 5050.
export default defineConfig({
  plugins: [react()],
  build: { outDir: '../web/dist', emptyOutDir: true },
  server: { proxy: { '/api': 'http://127.0.0.1:5050', '/timesheets': 'http://127.0.0.1:5050' } },
})
