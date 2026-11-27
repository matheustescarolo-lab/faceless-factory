import React from 'react';
import {Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Headline} from '../components/Headline';
import {chartFrame} from '../lib/chartLayout';
import {Scene} from '../types';
import {COLORS, FONT, compact, formatNumber} from '../theme';

// Tarjeta y area de trazado (px dentro de la tarjeta)
const CARD = {left: 40, top: 440, w: 1000, h: 820};
const LEGEND_H = 150;
const SVG_H = CARD.h - LEGEND_H;
const PAD = {l: 128, r: 46, t: 24, b: 76};
const PLOT_W = CARD.w - PAD.l - PAD.r;
const PLOT_H = SVG_H - PAD.t - PAD.b;
const MIN_SPAN = 8; // minimo de años visibles en el eje X
const X_MIN_GAP = 135;
const X_MAX_LABELS = 5;
const CALLOUT_FONT = 30;

/** Progreso del trazado (0-1) en el frame dado; Main.tsx lo usa para sincronizar SFX. */
export const revealProgress = (frame: number, durationFrames: number) => {
  const drawEnd = Math.max(30, Math.round(durationFrames * 0.72));
  return interpolate(frame, [8, drawEnd], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.inOut(Easing.cubic)});
};

export const revealRange = (scene: Scene) => {
  const n = scene.data.labels?.length ?? Math.max(2, ...(scene.data.series ?? []).map((s) => s.values.length));
  const last = n - 1;
  const to = Math.min(last, Math.max(1, scene.data.focus_index ?? last));
  const from = Math.min(to - 0.001, Math.max(0, scene.data.reveal_from ?? 0));
  return {from, to, last};
};

/** Frame (relativo a la escena) en que el trazado alcanza el indice dado, o null. */
export const frameReaching = (scene: Scene, index: number, durationFrames: number): number | null => {
  const {from, to} = revealRange(scene);
  if (index <= from || index > to) return null;
  for (let f = 0; f < durationFrames; f++) {
    if (from + (to - from) * revealProgress(f, durationFrames) >= index) return f;
  }
  return null;
};

const valueAt = (vals: number[], pos: number) => {
  const k = Math.min(Math.floor(pos), vals.length - 1);
  if (k >= vals.length - 1) return vals[vals.length - 1];
  return vals[k] + (vals[k + 1] - vals[k]) * (pos - k);
};

export const LineChartScene: React.FC<{scene: Scene; durationFrames: number}> = ({scene, durationFrames}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const series = scene.data.series ?? [];
  const labels = scene.data.labels ?? [];
  const markers = scene.data.event_markers ?? [];
  const prefix = scene.data.prefix ?? '';
  const suffix = scene.data.suffix ?? '';
  const {from, to, last} = revealRange(scene);
  const hasFocus = scene.data.focus_index != null && scene.data.focus_index < last;

  const p = revealProgress(frame, durationFrames);
  const g = chartFrame({labels, series, markers, from, to, last, hasFocus}, p,
    {padL: PAD.l, padT: PAD.t, plotW: PLOT_W, plotH: PLOT_H, minSpan: MIN_SPAN, minGap: X_MIN_GAP, maxLabels: X_MAX_LABELS, calloutFont: CALLOUT_FONT});
  const {pos, x, y, vMin, lines, xticks, yticks, shown, callouts} = g;
  const focusMarker = g.focus;

  const appear = spring({frame, fps, config: {damping: 14}});
  return (
    <div style={{position: 'absolute', inset: 0}}>
      <Headline text={scene.headline} top={230} />
      <div style={{position: 'absolute', left: CARD.left, top: CARD.top, width: CARD.w, height: CARD.h,
        transform: `scale(${0.88 + 0.12 * appear})`, opacity: appear,
        background: 'rgba(11,11,30,0.62)', borderRadius: 36, border: '4px solid rgba(255,255,255,0.15)'}}>
        {/* leyenda con valor en vivo */}
        <div style={{display: 'flex', justifyContent: 'space-around', paddingTop: 22, fontFamily: FONT, color: 'white', height: LEGEND_H}}>
          {series.map((s) => (
            <div key={s.name} style={{display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
              <div style={{display: 'flex', alignItems: 'center', gap: 12, fontWeight: 800, fontSize: 32}}>
                <div style={{width: 28, height: 28, background: s.color, borderRadius: 6, border: '3px solid #0b0b1e'}} />{s.name}
              </div>
              <div style={{fontWeight: 900, fontSize: 58, color: s.color, WebkitTextStroke: '8px #0b0b1e', paintOrder: 'stroke fill'}}>
                {prefix}{formatNumber(valueAt(s.values, pos) >= 10000 ? Math.round(valueAt(s.values, pos) / 1000) * 1000 : valueAt(s.values, pos), 0)}{suffix}
              </div>
            </div>
          ))}
        </div>
        <svg width={CARD.w} height={SVG_H} style={{position: 'absolute', top: LEGEND_H, left: 0, overflow: 'visible'}}>
          {yticks.map((v) => (
            <g key={v}>
              <line x1={PAD.l} x2={PAD.l + PLOT_W} y1={y(v)} y2={y(v)} stroke="rgba(255,255,255,0.12)" strokeWidth={3} />
              <text x={PAD.l - 16} y={y(v) + 11} fill="rgba(255,255,255,0.72)" fontSize={30} fontFamily={FONT} fontWeight={700} textAnchor="end">
                {prefix}{compact(v)}
              </text>
            </g>
          ))}
          {xticks.map((i) => (
            <text key={i} x={x(i)} y={PAD.t + PLOT_H + 52} fill="rgba(255,255,255,0.85)" fontSize={30} fontFamily={FONT} fontWeight={800}
              textAnchor={i === 0 ? 'start' : 'middle'}>{labels[i]}</text>
          ))}
          {/* lineas verticales de eventos */}
          {shown.map((m) => (
            <line key={`v${m.index}`} x1={x(m.index)} x2={x(m.index)} y1={PAD.t} y2={PAD.t + PLOT_H}
              stroke={m.color} strokeOpacity={m === focusMarker ? 0.55 : 0.25} strokeWidth={3} strokeDasharray="10 10" />
          ))}
          {series.map((s, si) => {
            const pts = lines[si];
            if (pts.length < 2) return null;
            const d = pts.map((q, i) => `${i ? 'L' : 'M'}${q[0].toFixed(1)},${q[1].toFixed(1)}`).join(' ');
            const area = `${d} L${pts[pts.length - 1][0].toFixed(1)},${y(vMin)} L${pts[0][0].toFixed(1)},${y(vMin)} Z`;
            const lp = pts[pts.length - 1];
            return (
              <g key={s.name}>
                {si === 0 && <path d={area} fill={s.color} opacity={0.14} />}
                <path d={d} fill="none" stroke="#0b0b1e" strokeWidth={17} strokeLinejoin="round" strokeLinecap="round" />
                <path d={d} fill="none" stroke={s.color} strokeWidth={9} strokeLinejoin="round" strokeLinecap="round" />
                <rect x={lp[0] - 14} y={lp[1] - 14} width={28} height={28} fill={s.color} stroke="#0b0b1e" strokeWidth={5} transform={`rotate(45 ${lp[0]} ${lp[1]})`} />
              </g>
            );
          })}
          {/* callouts escalonados */}
          {callouts.map((c) => {
            const m = shown.find((q) => `${q.index}` === c.id)!;
            const isFocus = m === focusMarker;
            const reach = frameReaching(scene, m.index, durationFrames);
            const s = reach == null ? 1 : spring({frame: frame - reach, fps, config: {damping: 11, stiffness: 170}});
            const pulse = isFocus ? 1 + 0.18 * Math.abs(Math.sin(frame / 6)) : 1;
            const b = c.box;
            const cx = b.x + b.w / 2;
            const fs = isFocus ? CALLOUT_FONT + 4 : CALLOUT_FONT;
            const edgeY = c.above ? b.y + b.h : b.y;
            return (
              <g key={c.id} opacity={Math.min(1, s * 1.4)}>
                <line x1={c.px} y1={c.py} x2={Math.min(Math.max(c.px, b.x + 16), b.x + b.w - 16)} y2={edgeY} stroke={m.color} strokeWidth={4} />
                <circle cx={c.px} cy={c.py} r={(isFocus ? 15 : 11) * pulse * s} fill={m.color} stroke="#0b0b1e" strokeWidth={5} />
                <g transform={`translate(${cx} ${b.y + b.h / 2}) scale(${0.6 + 0.4 * s}) translate(${-cx} ${-(b.y + b.h / 2)})`}>
                  <rect x={b.x} y={b.y} width={b.w} height={b.h} rx={14} fill={isFocus ? m.color : '#0b0b1e'} stroke={m.color} strokeWidth={4} />
                  <text x={cx} y={b.y + b.h / 2 + fs * 0.36} fill={isFocus ? '#0b0b1e' : 'white'} fontSize={fs} fontFamily={FONT} fontWeight={900} textAnchor="middle">
                    {m.label}
                  </text>
                </g>
              </g>
            );
          })}
        </svg>
      </div>
      {hasFocus || !scene.data.source ? null : <div style={{position: 'absolute', top: CARD.top + CARD.h + 18, left: 0, right: 0, textAlign: 'center',
        fontFamily: FONT, fontWeight: 700, fontSize: 24, color: 'rgba(255,255,255,0.5)'}}>{scene.data.source}</div>}
    </div>
  );
};

export const LINE_COLORS = COLORS;
