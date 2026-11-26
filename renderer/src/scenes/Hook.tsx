import React from 'react';
import {Img, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Headline} from '../components/Headline';
import {Scene} from '../types';

export const AssetImg: React.FC<{name?: string | null; size: number; top: number; delay?: number; float?: boolean}> = ({name, size, top, delay = 0, float = true}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  if (!name) return null;
  const s = spring({frame: frame - delay, fps, config: {damping: 9, stiffness: 140}});
  const bob = float ? Math.sin(frame / 12) * 14 : 0;
  return (
    <Img src={staticFile(`assets/${name}.png`)} style={{
      position: 'absolute', width: size, height: size, left: (1080 - size) / 2, top: top + bob,
      transform: `scale(${s}) rotate(${(1 - s) * -25}deg)`,
    }} />
  );
};

export const HookScene: React.FC<{scene: Scene}> = ({scene}) => {
  const frame = useCurrentFrame();
  const shake = frame < 18 ? Math.sin(frame * 2.2) * (18 - frame) * 0.9 : 0;
  const zoom = 1 + frame * 0.0012;
  return (
    <div style={{position: 'absolute', inset: 0, transform: `translateX(${shake}px) scale(${zoom})`}}>
      <Headline text={scene.headline} top={250} size={96} />
      <AssetImg name={scene.asset ?? 'character_shocked'} size={720} top={540} delay={4} />
    </div>
  );
};

export const CtaScene: React.FC<{scene: Scene; handle: string}> = ({scene, handle}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame: frame - 10, fps, config: {damping: 10}});
  const pulse = 1 + Math.sin(frame / 5) * 0.04;
  return (
    <div style={{position: 'absolute', inset: 0}}>
      <Headline text={scene.headline} top={250} size={88} />
      <AssetImg name={scene.asset ?? 'character_happy'} size={560} top={480} delay={2} />
      <div style={{position: 'absolute', top: 1060, left: 0, right: 0, display: 'flex', justifyContent: 'center'}}>
        <div style={{
          transform: `scale(${s * pulse})`, background: '#FF3B5C', color: 'white', borderRadius: 28,
          padding: '24px 56px', fontFamily: 'inherit', fontWeight: 900, fontSize: 54, boxShadow: '0 14px 0 #A3122E',
          border: '6px solid #0b0b1e',
        }}>SEGUIR {handle}</div>
      </div>
    </div>
  );
};
