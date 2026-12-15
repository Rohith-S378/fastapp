import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';

export default defineConfig({
  base: '/pharmacist/',
  publicDir: fileURLToPath(new URL('../../public/', import.meta.url)),
  server: {
    fs: { allow: [fileURLToPath(new URL('../../../', import.meta.url))] },
  },
});
