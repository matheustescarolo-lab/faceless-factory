import {loadFont} from '@remotion/fonts';
import {staticFile} from 'remotion';

// Fuente local (public/fonts): el render no depende de Google Fonts ni de internet
const fontFamily = 'MontserratLocal';
for (const weight of ['700', '800', '900']) {
  loadFont({family: fontFamily, url: staticFile(`fonts/montserrat-latin-${weight}-normal.woff2`), weight, format: 'woff2'});
}

export const FONT = `${fontFamily}, 'Arial Black', Arial, sans-serif`;

export const COLORS = {
  bgTop: '#12124a',
  bgBottom: '#3b1a6b',
  accent: '#FFD23F',
  win: '#2EE59D',
  lose: '#FF5A6E',
  neutral: '#7AA2FF',
  white: '#FFFFFF',
  ink: '#0b0b1e',
};

// Formato es-MX: 47,293.5
export const formatNumber = (v: number, decimals = 0) => {
  const neg = v < 0;
  const fixed = Math.abs(v).toFixed(decimals);
  const [int, dec] = fixed.split('.');
  const grouped = int.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return `${neg ? '-' : ''}${grouped}${dec ? '.' + dec : ''}`;
};

export const compact = (v: number) => {
  const a = Math.abs(v);
  const trim = (s: string) => s.replace(/\.0$/, '');
  if (a >= 1e6) return `${trim(formatNumber(v / 1e6, 1))}M`;
  if (a >= 1e3) return `${trim(formatNumber(v / 1e3, a >= 1e5 ? 0 : 1))}k`;
  return formatNumber(v, 0);
};

// zona segura vertical (Reels/Shorts/TikTok): evita UI superior, inferior y columna derecha
export const SAFE = {top: 210, bottom: 1500, left: 70, right: 150};
