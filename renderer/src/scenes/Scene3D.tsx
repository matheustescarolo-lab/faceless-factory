import React from 'react';
import {AbsoluteFill, Easing, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {CountUp} from '../components/CountUp';
import {Headline} from '../components/Headline';
import {MotionDiagram} from '../components/MotionDiagram';
import {CameraMotion, Scene} from '../types';
import {FONT, usePalette} from '../theme';

/** Ken Burns sutil (Biblia de estilo: 1.0 -> 1.07 alternando direccion). */
const MOTIONS: Record<CameraMotion, [[number, number, number], [number, number, number]]> = {
  zoom_in: [[1.0, 0, 0], [1.07, 0, -1.0]],
  zoom_out: [[1.07, 0, -1.0], [1.0, 0, 0]],
  pan_left: [[1.06, 2.2, 0], [1.06, -2.2, 0]],
  pan_right: [[1.06, -2.2, 0], [1.06, 2.2, 0]],
  pan_up: [[1.06, 0, 2.0], [1.06, 0, -2.0]],
  pan_down: [[1.06, 0, -2.0], [1.06, 0, 2.0]],
};

const Overlay: React.FC<{scene: Scene}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const palette = usePalette();
  const t = scene.overlay_type ?? 'none';
  const d: NonNullable<Scene['overlay_data']> = scene.overlay_data ?? {value: 0};
  const s = spring({frame: frame - 6, fps, config: {damping: 12, stiffness: 160}});
  if (t === 'none') return null;
  const box: React.CSSProperties = {
    position: 'absolute', top: 450, left: 0, right: 0, display: 'flex', flexDirection: 'column',
    alignItems: 'center', transform: `scale(${0.65 + 0.35 * s})`, opacity: Math.min(1, s * 1.5),
  };
  if (t === 'year') {
    return (
      <div style={box}>
        <div style={{
          fontFamily: FONT, fontWeight: 900, fontSize: 168, color: palette.accent, lineHeight: 1,
          padding: '8px 36px', borderRadius: 20, background: 'rgba(11,15,25,0.58)',
          border: `3px solid ${palette.accent}`,
          WebkitTextStroke: `8px ${palette.ink}`, paintOrder: 'stroke fill',
          boxShadow: '0 12px 32px rgba(0,0,0,0.45)',
        }}>{d.text}</div>
      </div>
    );
  }
  if (t === 'text') {
    return (
      <div style={box}>
        <div style={{
          fontFamily: FONT, fontWeight: 900, fontSize: 58, color: palette.white, background: palette.surface,
          padding: '14px 36px', borderRadius: 18, border: `4px solid ${palette.accent}`,
          boxShadow: '0 12px 28px rgba(0,0,0,0.45)', textTransform: 'uppercase', letterSpacing: 1,
        }}>{d.text}</div>
      </div>
    );
  }
  const value = d.value ?? 0;
  return (
    <div style={box}>
      <div style={{
        display: 'flex', flexDirection: 'column', alignItems: 'center',
        padding: '18px 40px', borderRadius: 24, background: 'rgba(11,15,25,0.62)',
        border: `3px solid ${value < 0 ? palette.lose : palette.win}`,
        boxShadow: '0 14px 36px rgba(0,0,0,0.5)',
      }}>
        <CountUp to={value} start={6} frames={32} decimals={d.decimals ?? 0} prefix={d.prefix ?? ''} suffix={d.suffix ?? ''} raw={d.raw}
          style={{fontFamily: FONT, fontWeight: 900, fontSize: 138, color: value < 0 ? palette.lose : palette.win, lineHeight: 1,
            WebkitTextStroke: `10px ${palette.ink}`, paintOrder: 'stroke fill'}} />
        {d.label ? <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 40, color: palette.white, textTransform: 'uppercase', marginTop: 8,
          letterSpacing: 1}}>{d.label}</div> : null}
      </div>
    </div>
  );
};

/** Particulas sutiles + barrido de luz editorial. */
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
      {Array.from({length: 12}).map((_, i) => {
        const x = rnd(i) * 1080;
        const y0 = rnd(i + 50) * 1920;
        const size = 5 + rnd(i + 100) * 16;
        const speed = 0.35 + rnd(i + 150) * 0.9;
        const y = ((y0 - frame * speed) % 1920 + 1920) % 1920;
        const o = 0.12 + 0.24 * Math.abs(Math.sin(frame / (22 + rnd(i + 200) * 28) + i));
        const warm = rnd(i + 250) > 0.5;
        return <div key={i} style={{position: 'absolute', left: x, top: y, width: size, height: size, borderRadius: '50%',
          background: warm ? palette.accent : palette.win, opacity: o, filter: `blur(${size / 4}px)`}} />;
      })}
      <AbsoluteFill style={{background: `linear-gradient(115deg, rgba(255,255,255,0) ${sweep - 20}%, rgba(255,255,255,0.06) ${sweep}%, rgba(255,255,255,0) ${sweep + 20}%)`}} />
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
    <AbsoluteFill style={{backgroundColor: palette.bgTop, overflow: 'hidden'}}>
      {scene.imagePath ? (
        <Img src={staticFile(scene.imagePath)} style={{width: '100%', height: '100%', objectFit: 'cover',
          transform: `translate(${tx}%, ${ty}%) scale(${sc})`, transformOrigin: '50% 48%'}} />
      ) : null}
      <Atmosphere seed={scene.id + (scene.imagePath ?? '')} durationFrames={durationFrames} />
      <MotionDiagram scene={scene} durationFrames={durationFrames} />
      {/* degradados limpios de legibilidad en zona superior (titular) e inferior (subtitulos) */}
      <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(11,15,25,0.82) 0%, rgba(11,15,25,0) 32%, rgba(11,15,25,0) 60%, rgba(11,15,25,0.80) 100%)'}} />
      <Headline text={scene.headline} top={225} size={86} />
      <Overlay scene={scene} />
    </AbsoluteFill>
  );
};
