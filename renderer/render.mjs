// Renderiza work/props.json -> work/final.mp4 con la API programatica de Remotion.
// Uso: node renderer/render.mjs [--props ../work/props.json] [--out ../work/final.mp4]
import {bundle} from '@remotion/bundler';
import {renderMedia, selectComposition} from '@remotion/renderer';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..');
const arg = (name, def) => {
  const i = process.argv.indexOf(name);
  return i > 0 ? path.resolve(process.argv[i + 1]) : def;
};
const propsPath = arg('--props', path.join(root, 'work', 'props.json'));
const outPath = arg('--out', path.join(root, 'work', 'final.mp4'));

const props = JSON.parse(fs.readFileSync(propsPath, 'utf8').replace(/^﻿/, ''));

// Copiar audio de narracion a public/ para servirlo con staticFile()
const publicWork = path.join(here, 'public', 'work');
fs.mkdirSync(publicWork, {recursive: true});
if (props.audio) {
  const src = path.join(root, 'work', path.basename(props.audio));
  fs.copyFileSync(src, path.join(publicWork, path.basename(props.audio)));
  props.audio = `work/${path.basename(props.audio)}`;
}
// Imagenes de escena (work/scenes/x.jpg -> public/work/scenes/x.jpg); se limpian las de videos anteriores
const publicScenes = path.join(publicWork, 'scenes');
fs.rmSync(publicScenes, {recursive: true, force: true});
fs.mkdirSync(publicScenes, {recursive: true});
for (const sc of props.scenes ?? []) {
  if (!sc.imagePath) continue;
  if (sc.imagePath.startsWith('library/') && fs.existsSync(path.join(here, 'public', sc.imagePath))) {
    continue;
  }
  const src = path.join(root, 'work', sc.imagePath);
  if (!fs.existsSync(src)) {
    console.warn(`[render] falta ${src}; la escena ${sc.id} ira sin imagen`);
    delete sc.imagePath;
    continue;
  }
  fs.copyFileSync(src, path.join(publicScenes, path.basename(src)));
  sc.imagePath = `work/scenes/${path.basename(src)}`;
}
if (props.music && !fs.existsSync(path.join(here, 'public', props.music))) {
  console.warn(`[render] falta ${props.music}; sin musica`);
  props.music = null;
}
// Navegador: REMOTION_BROWSER permite usar un Chrome ya instalado (CI / redes sin acceso a remotion.media)
const browserExecutable = process.env.REMOTION_BROWSER || null;
const concurrency = Number(process.env.RENDER_CONCURRENCY) || Math.max(1, Math.min(4, Math.floor(os.cpus().length / 2)));

console.log(`[render] bundling...`);
const serveUrl = await bundle({
  entryPoint: path.join(here, 'src', 'index.ts'),
  publicDir: path.join(here, 'public'),
  onProgress: () => undefined,
});

const composition = await selectComposition({serveUrl, id: 'Main', inputProps: props, browserExecutable});
console.log(`[render] ${composition.width}x${composition.height} @${composition.fps}fps, ${composition.durationInFrames} frames`);

let last = -1;
await renderMedia({
  composition,
  serveUrl,
  codec: 'h264',
  outputLocation: outPath,
  inputProps: props,
  crf: 20,
  pixelFormat: 'yuv420p',
  audioCodec: 'aac',
  audioBitrate: '192k',
  imageFormat: 'jpeg',
  jpegQuality: 90,
  concurrency,
  browserExecutable,
  chromiumOptions: {gl: process.env.REMOTION_GL || undefined},
  timeoutInMilliseconds: 120000,
  onProgress: ({progress}) => {
    const p = Math.floor(progress * 100);
    if (p >= last + 10) {
      last = p;
      console.log(`[render] ${p}%`);
    }
  },
});
console.log(`[render] OK -> ${outPath}`);
