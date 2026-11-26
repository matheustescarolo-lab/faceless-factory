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
import {COLORS, FONT} from './theme';

const SceneWrap: React.FC<{children: React.ReactNode; durationFrames: number; index: number; full: boolean}> = ({children, durationFrames, index, full}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  if (full) {
    // escenas 3D a pantalla completa: corte con destello breve (sin deslizar)
    const o = index === 0 ? 1 : interpolate(frame, [0, 4], [0, 1], {extrapolateRight: 'clamp'});
    return <AbsoluteFill style={{opacity: o, transform: `scale(${1.04 - 0.04 * o})`}}>{children}</AbsoluteFill>;
  }
  const enter = index === 0 ? 1 : spring({frame, fps, config: {damping: 15, stiffness: 130}});
  const exit = interpolate(frame, [durationFrames - 5, durationFrames], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const dir = index % 2 ? -1 : 1;
  return (
    <AbsoluteFill style={{opacity: exit, transform: `translateX(${(1 - enter) * 1080 * dir}px) scale(${0.92 + 0.08 * enter})`}}>
      {children}
    </AbsoluteFill>
  );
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
  whoosh: ['whoosh.wav', 0.32], pop: ['pop.wav', 0.42], ding: ['ding.wav', 0.3], impact: ['impact.wav', 0.38], riser: ['riser.wav', 0.25],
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
  if (scene.type === 'stat') out.push({file: 'ding.wav', offset: 40, volume: 0.28});
  if (scene.type === 'bar_chart') (scene.data.bars ?? []).forEach((_, i) => out.push({file: 'pop.wav', offset: 10 + i * 10, volume: 0.4}));
  if (scene.type === 'icons') (scene.data.items ?? []).forEach((_, i) => out.push({file: 'pop.wav', offset: 10 + i * 12, volume: 0.4}));
  return out.filter((h) => h.offset < dur);
};

/** Volumen de la musica con ducking bajo la voz (rampas de 0.25 s) y fundidos de entrada/salida. */
const musicVolumeAt = (frame: number, fps: number, total: number, scenes: Scene[], base: number) => {
  const t = frame / fps;
  const RAMP = 0.25;
  const DUCK = 0.32; // la musica baja al 32 % mientras hay voz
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
  return <div style={{position: 'absolute', top: 0, left: 0, height: 12, width: `${(frame / durationInFrames) * 100}%`, background: COLORS.accent}} />;
};

export const Main: React.FC<VideoProps> = ({scenes, words, audio, music, musicVolume = 0.16, fps, durationInFrames, brandHandle}) => {
  return (
    <AbsoluteFill style={{fontFamily: FONT, backgroundColor: COLORS.bgTop}}>
      <Background />
      {scenes.map((scene, i) => {
        const from = Math.round(scene.start * fps);
        const next = scenes[i + 1];
        const until = next ? Math.round(next.start * fps) : from + Math.round(scene.duration * fps);
        const dur = Math.max(1, until - from);
        const full = scene.visual_mode === 'ai_3d_scene' || scene.type === 'scene3d';
        return (
          <Sequence key={scene.id} from={from} durationInFrames={dur} name={`${scene.id}-${scene.type}`}>
            <SceneWrap durationFrames={dur} index={i} full={full}>{renderScene(scene, dur, brandHandle)}</SceneWrap>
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
  );
};
