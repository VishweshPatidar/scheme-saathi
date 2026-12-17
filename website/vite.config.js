import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// GitHub Pages serves the site from a folder named after the repository, not from the root of the address.
export default defineConfig(({ command, isPreview }) => ({
  base: command === 'build' || isPreview ? '/scheme-saathi/' : '/',
  plugins: [react()],
}));
