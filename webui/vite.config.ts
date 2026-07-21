import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { copyFileSync } from 'fs'
import { resolve } from 'path'

const staticDir = resolve(__dirname, '../src/bikescore_app/bna/web/static')

function copyToStatic(): import('vite').Plugin {
  return {
    name: 'copy-to-static',
    closeBundle() {
      const dist = resolve(__dirname, 'dist')
      const copies: [string, string][] = [
        ['index.html', 'index.html'],
        ['assets/index.js', 'assets/index.js'],
        ['assets/maplibre-gl.js', 'assets/maplibre-gl.js'],
        ['assets/index.css', 'assets/index.css'],
      ]
      for (const [src, dest] of copies) {
        copyFileSync(resolve(dist, src), resolve(staticDir, dest))
        console.log(`copied ${src} → static/${dest}`)
      }
    },
  }
}

export default defineConfig({
  plugins: [react(), copyToStatic()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
  build: {
    outDir: 'dist',
    rollupOptions: {
      output: {
        entryFileNames: 'assets/[name].js',
        chunkFileNames: 'assets/[name].js',
        assetFileNames: 'assets/[name].[ext]',
      },
    },
  },
})
