import React from 'react';
import {AbsoluteFill, Html5Audio, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Background} from './components/Background';
import {Subtitles} from './components/Subtitles';
import {BarChartScene} from './scenes/BarChart';
import {CtaScene, HookScene} from './scenes/Hook';
import {LineChartScene, frameReaching} from './scenes/LineChart';
import {Scene3D} from './scenes/Scene3D';
import {IconsScene, StatScene} from './scenes/Stat';
import {Scene, VideoProps} from './types';
import {FONT, Palette, ThemeContext, TransitionStyle, resolvePalette, usePalette} from './theme';

/**
 * Biblia de estilo:
 * - Corte seco entre escenas del mismo bloque visual (blockChange = false).
 * - Transicion suave solo cuando cambia el bloque (ai_3d_scene <-> full_chart).
 */
const SceneWrap: React.FC<{
  children: React.ReactNode;
  durationFrames: number;
  index: number;
  full: boolean;
  blockChange: boolean;
  transition: TransitionStyle;
}> = ({children, durationFrames, index, full, blockChange, transition}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  if (index === 0 || !blockChange) {
    return <AbsoluteFill>{children}</AbsoluteFill>;
  }

  if (full) {
    const o = interpolate(frame, [0, 7], [0, 1], {extrapolateRight: 'clamp'});
    if (transition === 'rise') {
      return <AbsoluteFill style={{opacity: o, transform: `translateY(${(1 - o) * 36}px)`}}>{children}</AbsoluteFill>;
    }
    if (transition === 'wipe') {
      const pct = (1 - o) * 14;
      return <AbsoluteFill style={{opacity: o, clipPath: `inset(${pct}% 0% ${pct}% 0%)`}}>{children}</AbsoluteFill>;
    }
    if (transition === 'zoom') {
      return <AbsoluteFill style={{opacity: o, transform: `scale(${0.96 + 0.04 * o})`}}>{children}</AbsoluteFill>;
    }
    return <AbsoluteFill style={{opacity: o, transform: `scale(${1.03 - 0.03 * o})`}}>{children}</AbsoluteFill>;
  }

  const enter = spring({frame, fps, config: {damping: 16, stiffness: 140}});
  const exit = interpolate(frame, [durationFrames - 4, durationFrames], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const dir = index % 2 ? -1 : 1;

  if (transition === 'zoom') {
    return <AbsoluteFill style={{opacity: Math.min(exit, enter * 1.4), transform: `scale(${0.86 + 0.14 * enter})`}}>{children}</AbsoluteFill>;
  }
  if (transition === 'rise') {
    return <AbsoluteFill style={{opacity: Math.min(exit, enter * 1.3), transform: `translateY(${(1 - enter) * 260}px)`}}>{children}</AbsoluteFill>;
  }
  if (transition === 'flip') {
    return (
      <AbsoluteFill style={{
        opacity: Math.min(exit, enter * 1.4),
        transform: `perspective(1400px) rotateY(${(1 - enter) * 22 * dir}deg) scale(${0.94 + 0.06 * enter})`,
      }}>{children}</AbsoluteFill>
    );
  }
  if (transition === 'wipe') {
    const clip = Math.max(0, (1 - enter) * 100);
    return <AbsoluteFill style={{opacity: exit, clipPath: dir > 0 ? `inset(0 ${clip}% 0 0)` : `inset(0 0 0 ${clip}%)`}}>{children}</AbsoluteFill>;
  }
  if (transition === 'fade_scale') {
    return <AbsoluteFill style={{opacity: Math.min(exit, enter), transform: `scale(${1.05 - 0.05 * enter})`}}>{children}</AbsoluteFill>;
  }
  return <AbsoluteFill style={{opacity: exit, transform: `translateX(${(1 - enter) * 640 * dir}px)`}}>{children}</AbsoluteFill>;
};

const renderScene = (scene: Scene, durationFrames: number, handle: string) => {
  if (scene.visual_mode === 'ai_3d_scene' || scene.type === 'scene3d') return <Scene3D scene={scene} durationFrames={durationFrames} />;
  switch (scene.type) {
    case 'line_chart':
      return <LineChartScene scene={scene} durationFrames={durationFrames} />;
    case 'bar_chart':
      return <BarChartScene scene={scene} />;
    case 'stat':
      return <StatScene scene={scene} />;
    case 'icons':
      return <IconsScene scene={scene} />;
    case 'cta':
      return <CtaScene scene={scene} handle={handle} />;
    default:
      return <HookScene scene={scene} />;
  }
};

type Hit = {file: string; offset: number; volume: number};
const SFX_FILE: Record<string, [string, number]> = {
  whoosh: ['whoosh.wav', 0.30], pop: ['pop.wav', 0.40], ding: ['ding.wav', 0.28], impact: ['impact.wav', 0.40], riser: ['riser.wav', 0.24],
};

const sfxFor = (scene: Scene, dur: number): Hit[] => {
  const out: Hit[] = [];
  const main = scene.sfx ?? (scene.visual_mode === 'full_chart' ? 'whoosh' : 'none');
  if (main !== 'none' && SFX_FILE[main]) out.push({file: SFX_FILE[main][0], offset: 0, volume: SFX_FILE[main][1]});
  if (scene.type === 'line_chart') {
    (scene.data.event_markers ?? []).forEach((m) => {
      const f = frameReaching(scene, m.index, dur);
      if (f != null) out.push({file: 'pop.wav', offset: f, volume: 0.45});
    });
  }
  if (scene.type === 'stat') out.push({file: 'ding.wav', offset: 36, volume: 0.28});
  if (scene.type === 'bar_chart') (scene.data.bars ?? []).forEach((_, i) => out.push({file: 'pop.wav', offset: 10 + i * 10, volume: 0.4}));
  if (scene.type === 'icons') (scene.data.items ?? []).forEach((_, i) => out.push({file: 'pop.wav', offset: 10 + i * 12, volume: 0.4}));
  return out.filter((h) => h.offset < dur);
};

/** Volumen de musica atmosferica (-20 a -24 dB) con ducking bajo la voz. */
const musicVolumeAt = (frame: number, fps: number, total: number, scenes: Scene[], base: number) => {
  const t = frame / fps;
  const RAMP = 0.25;
  const DUCK = 0.35;
  let speech = 0;
  for (const s of scenes) {
    if (s.audio_start == null || s.audio_dur == null) continue;
    const a = s.audio_start - 0.12;
    const b = s.audio_start + s.audio_dur + 0.12;
    const w = Math.min(1, Math.max(0, (t - (a - RAMP)) / RAMP), Math.max(0, ((b + RAMP) - t) / RAMP));
    speech = Math.max(speech, w);
  }
  const fade = Math.min(1, t / 0.6, Math.max(0, (total / fps - t) / 1.5));
  return base * (1 - (1 - DUCK) * speech) * fade;
};

const ProgressBar: React.FC = () => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const palette = usePalette();
  return <div style={{position: 'absolute', top: 0, left: 0, height: 10, width: `${(frame / durationInFrames) * 100}%`, background: palette.accent}} />;
};

const DisclaimerBadge: React.FC<{text: string}> = ({text}) => {
  const palette = usePalette();
  return (
    <div style={{
      position: 'absolute', top: 1515, left: 70, right: 150, textAlign: 'center',
      fontFamily: FONT, fontWeight: 700, fontSize: 22, color: palette.muted,
      textShadow: '0 2px 8px rgba(0,0,0,0.85)', letterSpacing: 0.3,
    }}>
      {text}
    </div>
  );
};

export const Main: React.FC<VideoProps> = (props) => {
  const {scenes, words, audio, music, musicVolume = 0.09, fps, durationInFrames, brandHandle} = props;
  const extra = props as VideoProps & {palette?: Partial<Palette>; disclaimer?: string};
  const palette = resolvePalette(extra.palette);
  const disclaimer = (extra.disclaimer ?? '').trim();

  return (
    <ThemeContext.Provider value={palette}>
      <AbsoluteFill style={{fontFamily: FONT, backgroundColor: palette.bgTop}}>
        <Background />
        {scenes.map((scene, i) => {
          const from = Math.round(scene.start * fps);
          const next = scenes[i + 1];
          const until = next ? Math.round(next.start * fps) : from + Math.round(scene.duration * fps);
          const dur = Math.max(1, until - from);
          const full = scene.visual_mode === 'ai_3d_scene' || scene.type === 'scene3d';
          const prevFull = i > 0 ? (scenes[i - 1].visual_mode === 'ai_3d_scene' || scenes[i - 1].type === 'scene3d') : full;
          const blockChange = i > 0 && full !== prevFull;
          const isLast = i === scenes.length - 1;
          return (
            <Sequence key={scene.id} from={from} durationInFrames={dur} name={`${scene.id}-${scene.type}`}>
              <SceneWrap durationFrames={dur} index={i} full={full} blockChange={blockChange} transition={palette.transition}>
                {renderScene(scene, dur, brandHandle)}
              </SceneWrap>
              {isLast && disclaimer ? <DisclaimerBadge text={disclaimer} /> : null}
              {sfxFor(scene, dur).map((s, k) => (
                <Sequence key={k} from={s.offset} layout="none">
                  <Html5Audio src={staticFile(`assets/${s.file}`)} volume={s.volume} />
                </Sequence>
              ))}
            </Sequence>
          );
        })}
        <Subtitles words={words} />
        <ProgressBar />
        <div style={{position: 'absolute', top: 40, right: 40, fontFamily: FONT, fontWeight: 800, fontSize: 30, color: 'rgba(255,255,255,0.55)'}}>{brandHandle}</div>
        {music ? (
          <Html5Audio src={staticFile(music)} loop loopVolumeCurveBehavior="extend"
            volume={(f) => musicVolumeAt(f, fps, durationInFrames, scenes, musicVolume)} />
        ) : null}
        {audio ? <Html5Audio src={staticFile(audio)} /> : null}
      </AbsoluteFill>
    </ThemeContext.Provider>
  );
};
