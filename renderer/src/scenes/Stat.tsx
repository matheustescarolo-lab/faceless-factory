import React from 'react';
import {Img, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {CountUp} from '../components/CountUp';
import {Headline} from '../components/Headline';
import {AssetImg} from './Hook';
import {Scene} from '../types';
import {FONT, usePalette} from '../theme';

export const StatScene: React.FC<{scene: Scene}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const palette = usePalette();
  const d = scene.data;
  const value = d.value ?? 0;
  const s = spring({frame: frame - 6, fps, config: {damping: 8, stiffness: 160}});
  const color = value < 0 ? palette.lose : palette.win;
  const bigText = `${d.prefix ?? ''}${Math.round(Math.abs(value))}${d.suffix ?? ''}`;
  const size = Math.min(230, Math.floor(1700 / Math.max(4, bigText.length)));
  return (
    <div style={{position: 'absolute', inset: 0}}>
      <Headline text={scene.headline} top={240} />
      <div style={{position: 'absolute', top: 500, left: 0, right: 0, textAlign: 'center', transform: `scale(${s})`}}>
        <CountUp to={value} start={6} frames={36} decimals={d.decimals ?? 0} prefix={d.prefix ?? ''} suffix={d.suffix ?? ''} raw={d.raw}
          style={{fontFamily: FONT, fontWeight: 900, fontSize: size, color, WebkitTextStroke: `18px ${palette.ink}`, paintOrder: 'stroke fill',
            textShadow: '0 16px 0 rgba(0,0,0,0.5)'}} />
        <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 56, color: palette.white, marginTop: 4, textTransform: 'uppercase',
          WebkitTextStroke: `8px ${palette.ink}`, paintOrder: 'stroke fill'}}>{d.label}</div>
      </div>
      <AssetImg name={scene.asset ?? (value < 0 ? 'chart_crash' : 'chart_up')} size={420} top={830} delay={14} />
    </div>
  );
};

export const IconsScene: React.FC<{scene: Scene}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const palette = usePalette();
  const items = scene.data.items ?? [];
  return (
    <div style={{position: 'absolute', inset: 0}}>
      <Headline text={scene.headline} top={240} />
      {items.map((it, i) => {
        const s = spring({frame: frame - 8 - i * 12, fps, config: {damping: 12}});
        return (
          <div key={i} style={{position: 'absolute', left: 80, right: 80, top: 520 + i * 245, height: 210, display: 'flex', alignItems: 'center', gap: 30,
            background: 'rgba(11,11,30,0.6)', borderRadius: 32, border: '4px solid rgba(255,255,255,0.18)', padding: '0 30px',
            transform: `translateX(${(1 - s) * (i % 2 ? 900 : -900)}px)`}}>
            <Img src={staticFile(`assets/${it.icon}.png`)} style={{width: 190, height: 190}} />
            <div style={{fontFamily: FONT, fontWeight: 900, fontSize: 58, color: palette.white, lineHeight: 1.05, textTransform: 'uppercase'}}>{it.text}</div>
          </div>
        );
      })}
    </div>
  );
};
