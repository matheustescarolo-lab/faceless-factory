import React from 'react';
import {AbsoluteFill, Easing, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {CountUp} from '../components/CountUp';
import {Headline} from '../components/Headline';
import {CameraMotion, Scene} from '../types';
import {FONT, usePalette} from '../theme';

/** Ken Burns: [escala, desplazamiento X %, desplazamiento Y %] al inicio y al final. */
const MOTIONS: Record<CameraMotion, [[number, number, number], [number, number, number]]> = {
  zoom_in: [[1.02, 0, 0], [1.16, 0, -1.5]],
  zoom_out: [[1.16, 0, -1.5], [1.02, 0, 0]],
  pan_left: [[1.14, 4, 0], [1.14, -4, 0]],
  pan_right: [[1.14, -4, 0], [1.14, 4, 0]],
  pan_up: [[1.14, 0, 4], [1.14, 0, -4]],
  pan_down: [[1.14, 0, -4], [1.14, 0, 4]],
};

const Overlay: React.FC<{scene: Scene}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const palette = usePalette();
  const t = scene.overlay_type ?? 'none';
  const d: NonNullable<Scene['overlay_data']> = scene.overlay_data ?? {value: 0};
  const s = spring({frame: frame - 8, fps, config: {damping: 10, stiffness: 150}});
  if (t === 'none') return null;
  const box: React.CSSProperties = {position: 'absolute', top: 470, left: 0, right: 0, display: 'flex', flexDirection: 'column',
    alignItems: 'center', transform: `scale(${0.4 + 0.6 * s})`, opacity: Math.min(1, s * 1.5)};
  if (t === 'year') {
    return (
      <div style={box}>
        <div style={{fontFamily: FONT, fontWeight: 900, fontSize: 210, color: palette.accent, lineHeight: 1,
          WebkitTextStroke: `16px ${palette.ink}`, paintOrder: 'stroke fill', textShadow: '0 14px 0 rgba(0,0,0,0.45)'}}>{d.text}</div>
      </div>
    );
  }
  if (t === 'text') {
    return (
      <div style={box}>
        <div style={{fontFamily: FONT, fontWeight: 900, fontSize: 70, color: palette.ink, background: palette.accent, padding: '14px 36px',
          borderRadius: 22, border: `6px solid ${palette.ink}`, boxShadow: '0 12px 0 rgba(0,0,0,0.45)', transform: 'rotate(-2deg)',
          textTransform: 'uppercase'}}>{d.text}</div>
      </div>
    );
  }
  const value = d.value ?? 0;
  return (
    <div style={box}>
      <CountUp to={value} start={8} frames={34} decimals={d.decimals ?? 0} prefix={d.prefix ?? ''} suffix={d.suffix ?? ''} raw={d.raw}
        style={{fontFamily: FONT, fontWeight: 900, fontSize: 170, color: value < 0 ? palette.lose : palette.win, lineHeight: 1,
          WebkitTextStroke: `16px ${palette.ink}`, paintOrder: 'stroke fill', textShadow: '0 14px 0 rgba(0,0,0,0.45)'}} />
      {d.label ? <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 52, color: palette.white, textTransform: 'uppercase', marginTop: 6,
        WebkitTextStroke: `8px ${palette.ink}`, paintOrder: 'stroke fill'}}>{d.label}</div> : null}
    </div>
  );
};

/** Particulas de luz flotando (bokeh) + barrido de luz + grano: da vida a la imagen fija. */
const Atmosphere: React.FC<{seed: string; durationFrames: number}> = ({seed, durationFrames}) => {
  const frame = useCurrentFrame();
  const palette = usePalette();
  let h = 0;
  for (const ch of seed) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  const rnd = (i: number) => {
    const x = Math.sin(h * 0.001 + i * 12.9898) * 43758.5453;
    return x - Math.floor(x);
  };
  const sweep = interpolate(frame, [0, durationFrames], [-40, 140], {extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      {Array.from({length: 18}).map((_, i) => {
        const x = rnd(i) * 1080;
        const y0 = rnd(i + 50) * 1920;
        const size = 6 + rnd(i + 100) * 22;
        const speed = 0.4 + rnd(i + 150) * 1.2;
        const y = ((y0 - frame * speed) % 1920 + 1920) % 1920;
        const o = 0.14 + 0.32 * Math.abs(Math.sin(frame / (20 + rnd(i + 200) * 30) + i));
        const warm = rnd(i + 250) > 0.5;
        return <div key={i} style={{position: 'absolute', left: x, top: y, width: size, height: size, borderRadius: '50%',
          background: warm ? palette.accent : palette.win, opacity: o, filter: `blur(${size / 4}px)`}} />;
      })}
      <AbsoluteFill style={{background: `linear-gradient(115deg, rgba(255,255,255,0) ${sweep - 20}%, rgba(255,230,180,0.10) ${sweep}%, rgba(255,255,255,0) ${sweep + 20}%)`}} />
      <AbsoluteFill style={{opacity: 0.07, mixBlendMode: 'overlay',
        backgroundImage: `repeating-radial-gradient(circle at ${(frame * 37) % 100}% ${(frame * 53) % 100}%, #fff 0 1px, transparent 1px 3px)`}} />
    </AbsoluteFill>
  );
};

export const Scene3D: React.FC<{scene: Scene; durationFrames: number}> = ({scene, durationFrames}) => {
  const frame = useCurrentFrame();
  const palette = usePalette();
  const [a, b] = MOTIONS[scene.camera_motion ?? 'zoom_in'] ?? MOTIONS.zoom_in;
  const k = interpolate(frame, [0, durationFrames], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.inOut(Easing.sin)});
  const sc = a[0] + (b[0] - a[0]) * k;
  const tx = a[1] + (b[1] - a[1]) * k;
  const ty = a[2] + (b[2] - a[2]) * k;
  return (
    <AbsoluteFill style={{backgroundColor: palette.ink, overflow: 'hidden'}}>
      {scene.imagePath ? (
        <Img src={staticFile(scene.imagePath)} style={{width: '100%', height: '100%', objectFit: 'cover',
          transform: `translate(${tx}%, ${ty}%) scale(${sc})`, transformOrigin: '50% 45%'}} />
      ) : null}
      <Atmosphere seed={scene.id + (scene.imagePath ?? '')} durationFrames={durationFrames} />
      {/* degradados de legibilidad arriba (titular) y abajo (subtitulos) */}
      <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(5,5,12,0.78) 0%, rgba(5,5,12,0) 34%, rgba(5,5,12,0) 58%, rgba(5,5,12,0.72) 100%)'}} />
      <Headline text={scene.headline} top={230} size={90} />
      <Overlay scene={scene} />
    </AbsoluteFill>
  );
};
