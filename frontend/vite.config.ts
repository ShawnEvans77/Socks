import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The build goes into web/dist, which Flask serves and git keeps, so running
// Socks needs only Python. `npm run dev` talks to a Socks already on port 5050.
// "/timesheets/" is the PDFs. "/timesheets" alone is a page, so the slash matters.
// Socks refuses changes from other addresses, so the page's own one is passed on.
const socks = { target: 'http://127.0.0.1:5050', changeOrigin: false }

export default defineConfig({
  plugins: [react()],
  build: { outDir: '../web/dist', emptyOutDir: true },
  server: { proxy: { '/api': socks, '/timesheets/': socks } },
})
