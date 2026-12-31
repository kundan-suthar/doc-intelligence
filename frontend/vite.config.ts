import react from '@vitejs/plugin-react'
import { createRequire } from 'node:module'
import path from 'node:path'
import { loadEnv, normalizePath } from 'vite'
import { viteStaticCopy } from 'vite-plugin-static-copy'
import { defineConfig } from 'vitest/config'

const require = createRequire(import.meta.url)
// Resolved from react-pdf, whose version of pdfjs-dist is the one that runs.
const reactPdf = createRequire(require.resolve('react-pdf'))
const pdfjsDir = path.dirname(reactPdf.resolve('pdfjs-dist/package.json'))

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const proxy = {
    '/api': {
      target: env.BACKEND_URL || 'http://127.0.0.1:8000',
      changeOrigin: true,
      rewrite: (path: string) => path.replace(/^\/api/, ''),
    },
  }
  return {
    plugins: [
      react(),
      // Files PDF.js loads on demand: fonts, Asian text and scanned images.
      viteStaticCopy({
        targets: ['cmaps', 'standard_fonts', 'wasm', 'iccs'].map((name) => ({
          src: normalizePath(path.join(pdfjsDir, name)),
          dest: `pdfjs/${name}`,
          rename: { stripBase: true as const },
        })),
      }),
    ],
    server: { port: 5173, proxy },
    preview: { port: 4173, proxy },
  }
})
