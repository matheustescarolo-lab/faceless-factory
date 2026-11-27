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
  bgTop: '#0B0F19',
  bgBottom: '#131B2E',
  accent: '#FFD23F',
  win: '#10B981',
  lose: '#EF4444',
  neutral: '#3B82F6',
  white: '#FFFFFF',
  ink: '#060911',
};

export type TransitionStyle = 'slide' | 'zoom' | 'rise' | 'flip' | 'wipe' | 'fade_scale';
export type SubtitleStyle = 'pill' | 'sharp' | 'outline' | 'glow';

export type Palette = {
  id: string;
  name: string;
  bgTop: string;
  bgBottom: string;
  surface: string;
  gridColor: string;
  glowColor: string;
  cubeColors: [string, string, string, string];
  accent: string;
  win: string;
  lose: string;
  neutral: string;
  crash: string;
  white: string;
  muted: string;
  ink: string;
  subtitleActive: string;
  subtitleKeyword: string;
  subtitleBg: string;
  subtitleStyle: SubtitleStyle;
  transition: TransitionStyle;
};

export const DEFAULT_PALETTE: Palette = {
  id: 'dark_tech_emerald',
  name: 'Dark Tech Emerald',
  bgTop: '#0B0F19',
  bgBottom: '#131B2E',
  surface: '#131B2E',
  gridColor: 'rgba(16,185,129,0.26)',
  glowColor: 'rgba(59,130,246,0.20)',
  cubeColors: ['#10B981', '#3B82F6', '#34D399', '#60A5FA'],
  accent: '#3B82F6',
  win: '#10B981',
  lose: '#EF4444',
  neutral: '#3B82F6',
  crash: '#EF4444',
  white: '#FFFFFF',
  muted: '#94A3B8',
  ink: '#060911',
  subtitleActive: '#FFFFFF',
  subtitleKeyword: '#10B981',
  subtitleBg: 'rgba(11,15,25,0.62)',
  subtitleStyle: 'pill',
  transition: 'fade_scale',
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
