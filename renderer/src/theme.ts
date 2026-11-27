import React, {createContext, useContext} from 'react';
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

export type TransitionStyle = 'slide' | 'zoom' | 'rise' | 'flip' | 'wipe' | 'fade_scale';
export type SubtitleStyle = 'pill' | 'sharp' | 'outline' | 'glow';

export type Palette = {
  id: string;
  name: string;
  bgTop: string;
  bgBottom: string;
  gridColor: string;
  glowColor: string;
  cubeColors: [string, string, string, string];
  accent: string;
  win: string;
  lose: string;
  neutral: string;
  crash: string;
  white: string;
  ink: string;
  subtitleActive: string;
  subtitleKeyword: string;
  subtitleBg: string;
  subtitleStyle: SubtitleStyle;
  transition: TransitionStyle;
};

export const DEFAULT_PALETTE: Palette = {
  id: 'midnight_emerald',
  name: 'Midnight Emerald',
  bgTop: COLORS.bgTop,
  bgBottom: COLORS.bgBottom,
  gridColor: 'rgba(122,162,255,0.35)',
  glowColor: 'rgba(255,210,63,0.18)',
  cubeColors: ['#FFD23F', '#2EE59D', '#FF5A6E', '#7AA2FF'],
  accent: COLORS.accent,
  win: COLORS.win,
  lose: COLORS.lose,
  neutral: COLORS.neutral,
  crash: COLORS.lose,
  white: COLORS.white,
  ink: COLORS.ink,
  subtitleActive: COLORS.accent,
  subtitleKeyword: COLORS.win,
  subtitleBg: 'rgba(5,5,12,0.42)',
  subtitleStyle: 'pill',
  transition: 'slide',
};

export const resolvePalette = (raw?: Partial<Palette> | null): Palette => {
  if (!raw || typeof raw !== 'object') return DEFAULT_PALETTE;
  const cubes = Array.isArray(raw.cubeColors) && raw.cubeColors.length >= 4
    ? ([raw.cubeColors[0], raw.cubeColors[1], raw.cubeColors[2], raw.cubeColors[3]] as [string, string, string, string])
    : DEFAULT_PALETTE.cubeColors;
  return {
    ...DEFAULT_PALETTE,
    ...raw,
    cubeColors: cubes,
  };
};

export const ThemeContext = createContext<Palette>(DEFAULT_PALETTE);
export const usePalette = () => useContext(ThemeContext);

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
