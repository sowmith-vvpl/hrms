import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, URL } from 'node:url';
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function parseSimpleEnvFile(filePath) {
  if (!fs.existsSync(filePath)) return {};
  const out = {};
  for (const rawLine of fs.readFileSync(filePath, 'utf-8').split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith('#')) continue;
    const eq = line.indexOf('=');
    if (eq === -1) continue;
    out[line.slice(0, eq).trim()] = line.slice(eq + 1).trim();
  }
  return out;
}

function getLoopbackHost() {
  const interfaces = Object.values(os.networkInterfaces()).flat();
  const internalV4 = interfaces.find((iface) => iface && iface.internal && iface.family === 'IPv4');
  return internalV4 ? internalV4.address : '';
}

function resolveDevProxyTarget(env) {
  if (env.VITE_DEV_PROXY_TARGET && env.VITE_DEV_PROXY_TARGET.trim()) {
    return env.VITE_DEV_PROXY_TARGET.trim().replace(/\/+$/, '');
  }

  const backendEnv = parseSimpleEnvFile(path.resolve(__dirname, '../backend/.env'));
  const port = backendEnv.PORT;
  if (!port) return undefined;

  const rawHost = (backendEnv.HOST || '').trim();
  const isWildcardBind = !rawHost || rawHost.startsWith('0.') || rawHost === '::';
  const targetHost = isWildcardBind ? getLoopbackHost() : rawHost;
  return targetHost ? `http://${targetHost}:${port}` : undefined;
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, __dirname, '');
  const proxyTarget = resolveDevProxyTarget(env);
  const apiProxy = proxyTarget
    ? {
        '/api': {
          target: proxyTarget,
          changeOrigin: true,
          secure: false,
        },
      }
    : undefined;

  return {
    plugins: [react()],
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url)),
      },
    },
    server: {
      // Listen on all network/Wi-Fi interfaces so phones/laptops on any Wi-Fi work same-origin
      host: true,
      proxy: apiProxy,
    },
    preview: {
      host: true,
      proxy: apiProxy,
    },
    optimizeDeps: {
      include: ['lucide-react'],
    },
  };
});
