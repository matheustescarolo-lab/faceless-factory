import React, {useMemo} from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Word} from '../types';
import {FONT, SAFE, usePalette} from '../theme';

type Chunk = {words: Word[]; start: number; end: number};

const MAX_WORDS = 3;
const MAX_CHARS = 16; // 1 linea a 84px dentro de la zona segura
const CENTER_Y = 1390; // centro vertical: debajo de graficas (<=1270) y encima de la UI inferior (>=1500)

const buildChunks = (words: Word[]): Chunk[] => {
  const chunks: Chunk[] = [];
  let cur: Word[] = [];
  const flush = () => {
    if (cur.length) chunks.push({words: cur, start: cur[0].start, end: cur[cur.length - 1].end});
    cur = [];
  };
  words.forEach((w, i) => {
    const prev = words[i - 1];
    const gap = prev ? w.start - prev.end : 0;
    const chars = cur.reduce((n, x) => n + x.text.length + 1, 0) + w.text.length;
    if (cur.length && (cur.length >= MAX_WORDS || chars > MAX_CHARS || gap > 0.35)) flush();
    cur.push(w);
    if (/[.,!?;:…]$/.test(w.text)) flush();
  });
  flush();
  return chunks;
};

const isKeyword = (t: string) => /\d|%|\$|€/.test(t);

export const Subtitles: React.FC<{words: Word[]}> = ({words}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const palette = usePalette();
  const t = frame / fps;
  const chunks = useMemo(() => buildChunks(words), [words]);

  const idx = chunks.findIndex((c, i) => t >= c.start - 0.05 && t < Math.min(chunks[i + 1]?.start ?? Infinity, c.end + 0.5));
  if (idx < 0) return null;
  const chunk = chunks[idx];
  const pop = spring({frame: frame - Math.round(chunk.start * fps), fps, config: {damping: 12, stiffness: 220, mass: 0.6}});
  const longest = Math.max(...chunk.words.map((w) => w.text.length));
  const size = chunk.words.reduce((n, w) => n + w.text.length + 1, 0) > 14 || longest > 11 ? 74 : 84;

  const boxStyle: React.CSSProperties =
    palette.subtitleStyle === 'sharp'
      ? {padding: '10px 26px', borderRadius: 10, background: palette.subtitleBg, borderBottom: `6px solid ${palette.accent}`}
      : palette.subtitleStyle === 'outline'
        ? {padding: '6px 14px', borderRadius: 0, background: 'transparent'}
        : palette.subtitleStyle === 'glow'
          ? {padding: '10px 24px', borderRadius: 28, background: palette.subtitleBg, border: `3px solid ${palette.accent}`, boxShadow: `0 0 28px ${palette.glowColor}`}
          : {padding: '10px 22px', borderRadius: 26, background: palette.subtitleBg};

  return (
    <div style={{position: 'absolute', left: SAFE.left, right: SAFE.right, top: CENTER_Y - 70, height: 140,
      display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
      <div style={{display: 'flex', flexWrap: 'wrap', justifyContent: 'center', alignItems: 'center', rowGap: 4,
        ...boxStyle,
        transform: `scale(${0.75 + 0.25 * pop})`, opacity: Math.min(1, pop * 1.6)}}>
        {chunk.words.map((w, i) => {
          const active = t >= w.start - 0.03 && t < w.end + 0.05;
          const said = t >= w.start - 0.03;
          const color = active ? palette.subtitleActive : isKeyword(w.text) ? palette.subtitleKeyword : palette.white;
          return (
            <span key={i} style={{
              fontFamily: FONT, fontWeight: 900, fontSize: size, lineHeight: 1.1, textTransform: 'uppercase',
              color, opacity: said ? 1 : 0.55, margin: '0 16px',
              WebkitTextStroke: `${palette.subtitleStyle === 'outline' ? 15 : 12}px ${palette.ink}`,
              paintOrder: 'stroke fill', textShadow: '0 8px 0 rgba(0,0,0,0.55)',
              transform: `scale(${active ? 1.07 : 1})`, display: 'inline-block', whiteSpace: 'nowrap',
            }}>{w.text}</span>
          );
        })}
      </div>
    </div>
  );
};
