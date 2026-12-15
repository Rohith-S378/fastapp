import { createHash } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';

const root = fileURLToPath(new URL('.', import.meta.url));
const publicDirectory = resolve(root, 'public');

function patientWorker() {
  return {
    name: 'maatra-patient-worker',
    apply: 'build',
    enforce: 'post',
    generateBundle(_options, bundle) {
      const staticFiles = ['manifest.webmanifest', 'icon-192.png', 'icon-512.png'];
      for (const directory of ['pictograms', 'audio/en', 'audio/ta', 'audio/hi']) {
        const extension = directory === 'pictograms' ? '.svg' : '.mp3';
        const files = readdirSync(resolve(publicDirectory, directory)).filter((name) => name.endsWith(extension));
        if (!files.length) throw new Error(`No offline assets in ${directory}`);
        staticFiles.push(...files.map((name) => `${directory}/${name}`));
      }

      const worker = readFileSync(resolve(root, 'service-worker.js'), 'utf8');
      const hash = createHash('sha256').update(worker);
      for (const file of staticFiles.sort()) hash.update(file).update(readFileSync(resolve(publicDirectory, file)));
      const bundleFiles = Object.keys(bundle).filter((name) => !name.endsWith('.map')).sort();
      for (const file of bundleFiles) {
        const item = bundle[file];
        hash.update(file).update(item.type === 'chunk' ? item.code : item.source);
      }
      const urls = [...new Set([...staticFiles, ...bundleFiles, 'index.html'])].map((file) => `/${file}`);
      this.emitFile({
        type: 'asset',
        fileName: 'service-worker.js',
        source: worker.replace('__PRECACHE_URLS__', JSON.stringify(urls))
          .replace('__CACHE_VERSION__', hash.digest('hex').slice(0, 16)),
      });
    },
  };
}

const proxy = { '/api': 'http://127.0.0.1:8000' };

export default defineConfig({
  plugins: [tailwindcss(), patientWorker()],
  resolve: { dedupe: ['react', 'react-dom'] },
  server: { proxy },
  preview: { proxy },
});
