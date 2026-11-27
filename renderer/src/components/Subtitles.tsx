import React, {useMemo} from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Word} from '../types';
import {FONT, SAFE, usePalette} from '../theme';

type Chunk = {words: Word[]; start: number; end: number};

// Biblia de estilo: bloques de 2-4 palabras en zona segura
const MAX_WORDS = 4;
const MAX_CHARS = 22;
const CENTER_Y = 1390; // debajo de graficas (<=1270) y encima de la UI inferior (>=1500)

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
    if (/[.,!?;:…]$/.test(w.text) && cur.length >= 2) flush();
  });
  flush();
  // evitar bloques huerfanos de 1 sola palabra cuando se pueden unir sin exceder MAX_WORDS
  const merged: Chunk[] = [];
  for (const ch of chunks) {
    const prev = merged[merged.length - 1];
    if (ch.words.length === 1 && prev && prev.words.length < MAX_WORDS && (ch.start - prev.end) < 0.35) {
      const combinedChars = [...prev.words, ...ch.words].reduce((n, x) => n + x.text.length + 1, 0);
      if (combinedChars <= MAX_CHARS + 2) {
        prev.words = [...prev.words, ...ch.words];
        prev.end = ch.end;
        continue;
      }
    }
    merged.push(ch);
  }
  return merged;
};

const KEYWORD_RE = /\d|%|\$|€|^(oro|banco|bolsa|crisis|millones|mil|veces|cero|doble|triple|ganó|perdió|cayó|subió|récord|verdad|mito|error|nunca|siempre|cerebro|datos)$/i;
const isKeyword = (t: string) => KEYWORD_RE.test(t.replace(/[.,!?;:…¿¡"()]/g, ''));

export const Subtitles: React.FC<{words: Word[]}> = ({words}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const palette = usePalette();
  const t = frame / fps;
  const chunks = useMemo(() => buildChunks(words), [words]);

  const idx = chunks.findIndex((c, i) => t >= c.start - 0.05 && t < Math.min(chunks[i + 1]?.start ?? Infinity, c.end + 0.5));
  if (idx < 0) return null;
  const chunk = chunks[idx];
  const pop = spring({frame: frame - Math.round(chunk.start * fps), fps, config: {damping: 13, stiffness: 230, mass: 0.55}});
  const totalChars = chunk.words.reduce((n, w) => n + w.text.length + 1, 0);
  const longest = Math.max(...chunk.words.map((w) => w.text.length));
  const size = totalChars > 19 || longest > 12 ? 62 : totalChars > 15 ? 70 : 76;

  return (
    <div style={{
      position: 'absolute', left: SAFE.left, right: SAFE.right, top: CENTER_Y - 78, height: 156,
      display: 'flex', alignItems: 'center', justifyContent: 'center',
    }}>
      <div style={{
        display: 'flex', flexWrap: 'wrap', justifyContent: 'center', alignItems: 'center', gap: '10px 24px',
        padding: '10px 24px', borderRadius: 22, background: palette.subtitleBg,
        transform: `scale(${0.86 + 0.14 * pop})`, opacity: Math.min(1, pop * 1.8),
      }}>
        {chunk.words.map((w, i) => {
          const active = t >= w.start - 0.03 && t < w.end + 0.06;
          const kw = isKeyword(w.text);
          if (kw) {
            return (
              <span key={i} style={{
                fontFamily: FONT, fontWeight: 900, fontSize: size, lineHeight: 1.05, textTransform: 'uppercase',
                color: palette.ink, background: palette.subtitleKeyword,
                padding: '4px 16px', borderRadius: 14,
                boxShadow: active ? `0 0 20px ${palette.subtitleKeyword}` : '0 4px 10px rgba(0,0,0,0.35)',
                transform: `scale(${active ? 1.08 : 1})`, opacity: active ? 1 : 0.9,
                display: 'inline-block', whiteSpace: 'nowrap',
              }}>{w.text}</span>
            );
          }
          return (
            <span key={i} style={{
              fontFamily: FONT, fontWeight: 900, fontSize: size, lineHeight: 1.08, textTransform: 'uppercase',
              color: active ? palette.white : palette.muted,
              WebkitTextStroke: `8px ${palette.ink}`, paintOrder: 'stroke fill',
              textShadow: '0 6px 0 rgba(0,0,0,0.45)',
              transform: `scale(${active ? 1.06 : 1})`, display: 'inline-block', whiteSpace: 'nowrap',
            }}>{w.text}</span>
          );
        })}
      </div>
    </div>
  );
};
