// Renderiza cuadros clave (QA visual rapido, sin video completo) -> work/qa/*.jpg + hoja de contacto.
// Uso: node renderer/stills.mjs [--props ../work/props.json] [--frames 120,300]
// Por defecto: 2 cuadros por escena (40 % y 92 % de su duracion).
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..');
const argv = process.argv;
const arg = (n, d) => (argv.indexOf(n) > 0 ? argv[argv.indexOf(n) + 1] : d);
const propsPath = path.resolve(arg('--props', path.join(root, 'work', 'props.json')));
const props = JSON.parse(fs.readFileSync(propsPath, 'utf8').replace(/^﻿/, ''));
const outDir = path.join(root, 'work', 'qa');
fs.rmSync(outDir, {recursive: true, force: true});
fs.mkdirSync(outDir, {recursive: true});

// mismas rutas que render.mjs
const publicWork = path.join(here, 'public', 'work');
fs.mkdirSync(path.join(publicWork, 'scenes'), {recursive: true});
if (props.audio) {
  fs.copyFileSync(path.join(root, 'work', path.basename(props.audio)), path.join(publicWork, path.basename(props.audio)));
  props.audio = `work/${path.basename(props.audio)}`;
}
for (const sc of props.scenes) {
  if (!sc.imagePath) continue;
  if (sc.imagePath.startsWith('library/') && fs.existsSync(path.join(here, 'public', sc.imagePath))) {
    continue;
  }
  const src = path.join(root, 'work', sc.imagePath);
  if (fs.existsSync(src)) {
    fs.copyFileSync(src, path.join(publicWork, 'scenes', path.basename(src)));
    sc.imagePath = `work/scenes/${path.basename(src)}`;
  } else delete sc.imagePath;
}

const fps = props.fps;
let frames = arg('--frames', null)?.split(',').map(Number);
if (!frames) {
  frames = [];
  props.scenes.forEach((s) => [0.4, 0.92].forEach((k) => frames.push(Math.round((s.start + s.duration * k) * fps))));
}
frames = frames.filter((f) => f < props.durationInFrames);

const browserExecutable = process.env.REMOTION_BROWSER || null;
const serveUrl = await bundle({entryPoint: path.join(here, 'src', 'index.ts'), publicDir: path.join(here, 'public'), onProgress: () => undefined});
const composition = await selectComposition({serveUrl, id: 'Main', inputProps: props, browserExecutable});
for (const f of frames) {
  const out = path.join(outDir, `f${String(f).padStart(5, '0')}.jpg`);
  await renderStill({composition, serveUrl, frame: f, output: out, inputProps: props, imageFormat: 'jpeg', jpegQuality: 85, browserExecutable});
  console.log(`[stills] ${out}`);
}
