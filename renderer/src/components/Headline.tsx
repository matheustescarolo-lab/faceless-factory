import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {FONT, usePalette} from '../theme';

export const Headline: React.FC<{text: string; top?: number; size?: number; color?: string}> = ({text, top = 260, size = 84, color}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const palette = usePalette();
  const baseColor = color ?? palette.white;
  const words = text.split(/\s+/).filter(Boolean);
  return (
    <div style={{position: 'absolute', top, left: 60, right: 60, display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: '0 20px'}}>
      {words.map((w, i) => {
        const s = spring({frame: frame - 3 - i * 3, fps, config: {damping: 11, stiffness: 180}});
        return (
          <span key={i} style={{
            fontFamily: FONT, fontWeight: 900, fontSize: size, lineHeight: 1.1, color: i % 3 === 1 ? palette.accent : baseColor,
            transform: `translateY(${(1 - s) * 80}px) scale(${0.5 + 0.5 * s})`, opacity: Math.min(1, s), display: 'inline-block',
            WebkitTextStroke: `10px ${palette.ink}`, paintOrder: 'stroke fill', textShadow: '0 8px 0 rgba(0,0,0,0.5)',
          }}>{w}</span>
        );
      })}
    </div>
  );
};
