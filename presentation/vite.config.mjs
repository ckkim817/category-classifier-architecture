import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import { viteSingleFile } from 'vite-plugin-singlefile';

// 장면과 글꼴은 scripts/build.mjs가 플러그인으로 넣습니다.
export default defineConfig({
  root: fileURLToPath(new URL('./src', import.meta.url)),
  base: './',
  publicDir: false,
  logLevel: 'warn',
  plugins: [viteSingleFile()],
  build: {
    target: 'es2022',
    // 폴리필을 켜 두면 묶인 스크립트에 fetch 호출이 남습니다.
    modulePreload: { polyfill: false },
    emptyOutDir: true,
  },
});
