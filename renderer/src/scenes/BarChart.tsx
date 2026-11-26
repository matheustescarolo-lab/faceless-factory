import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Headline} from '../components/Headline';
import {Scene} from '../types';
import {FONT, compact} from '../theme';

const shadeHex = (hex: string, f: number) => {
  const n = parseInt(hex.replace('#', ''), 16);
  const c = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => Math.max(0, Math.min(255, Math.round(v * f))));
  return `rgb(${c.join(',')})`;
};

const wrap = (text: string, max: number): string[] => {
  const lines: string[] = [];
  let cur = '';
  text.split(/\s+/).forEach((w) => {
    if (cur && (cur + ' ' + w).length > max) {
      lines.push(cur);
      cur = w;
    } else cur = cur ? `${cur} ${w}` : w;
  });
  if (cur) lines.push(cur);
  return lines.slice(0, 2);
};

const W = 960;
const H = 760;
const BASE = 640;
const DEPTH = 40;

export const BarChartScene: React.FC<{scene: Scene}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const bars = scene.data.bars ?? [];
  const maxV = Math.max(...bars.map((b) => b.value), 1);
  const slot = (W - 80) / Math.max(1, bars.length);
  const bw = Math.min(200, slot * 0.6);
  const maxH = 470;
  const prefix = scene.data.prefix ?? '';
  const suffix = scene.data.suffix ?? '';

  return (
    <div style={{position: 'absolute', inset: 0}}>
      <Headline text={scene.headline} top={240} />
      <svg width={W} height={H} style={{position: 'absolute', left: 60, top: 470}}>
        {/* suelo */}
        <polygon points={`20,${BASE} ${W - 20},${BASE} ${W - 20 + DEPTH},${BASE - DEPTH} ${20 + DEPTH},${BASE - DEPTH}`} fill="rgba(255,255,255,0.12)" />
        {bars.map((b, i) => {
          const g = spring({frame: frame - 8 - i * 10, fps, config: {damping: 13, stiffness: 90}});
          const h = Math.max(6, (b.value / maxV) * maxH * g);
          const x0 = 40 + i * slot + (slot - bw) / 2;
          const y0 = BASE - h;
          const val = b.value * Math.min(1, g);
          return (
            <g key={b.label + i}>
              <rect x={x0} y={y0} width={bw} height={h} fill={b.color} stroke="#0b0b1e" strokeWidth={5} />
              <polygon points={`${x0},${y0} ${x0 + DEPTH},${y0 - DEPTH} ${x0 + bw + DEPTH},${y0 - DEPTH} ${x0 + bw},${y0}`} fill={shadeHex(b.color, 1.25)} stroke="#0b0b1e" strokeWidth={5} strokeLinejoin="round" />
              <polygon points={`${x0 + bw},${y0} ${x0 + bw + DEPTH},${y0 - DEPTH} ${x0 + bw + DEPTH},${BASE - DEPTH} ${x0 + bw},${BASE}`} fill={shadeHex(b.color, 0.65)} stroke="#0b0b1e" strokeWidth={5} strokeLinejoin="round" />
              {/* lineas de bloque */}
              {Array.from({length: Math.floor(h / 60)}, (_, k) => (
                <line key={k} x1={x0} x2={x0 + bw} y1={BASE - (k + 1) * 60} y2={BASE - (k + 1) * 60} stroke="rgba(0,0,0,0.18)" strokeWidth={4} />
              ))}
              <text x={x0 + bw / 2 + DEPTH / 2} y={y0 - DEPTH - 22} fill="white" fontSize={50} fontFamily={FONT} fontWeight={900} textAnchor="middle"
                stroke="#0b0b1e" strokeWidth={10} paintOrder="stroke" opacity={Math.min(1, g * 1.4)}>
                {prefix}{compact(val)}{suffix}
              </text>
              <text x={x0 + bw / 2} y={BASE + 58} fill="white" fontSize={bars.length > 3 ? 30 : 38} fontFamily={FONT} fontWeight={800} textAnchor="middle"
                stroke="#0b0b1e" strokeWidth={8} paintOrder="stroke">
                {wrap(b.label, bars.length > 3 ? 8 : 11).map((ln, k) => (
                  <tspan key={k} x={x0 + bw / 2} dy={k ? 42 : 0}>{ln}</tspan>
                ))}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
};
