import React from 'react';
import {AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Scene} from '../types';
import {usePalette} from '../theme';

type DiagramKind = 'airflow_down' | 'airflow_up' | 'speed' | 'crash_drop' | 'growth_up' | 'focus_reticle' | 'none';

const norm = (s: string) =>
  s
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '');

function detectDiagram(scene: Scene): {primary: DiagramKind; withSpeed: boolean; withImpact: boolean} {
  const txt = norm(`${scene.headline ?? ''} ${scene.narration ?? ''}`);
  const withImpact = scene.sfx === 'impact';
  const withSpeed = /\b(km\/h|velocidad|rapido|aceler|formula|monoplaza|carrera|jet|supersonic|moto|tunel)\b/.test(txt);

  // 1. Flujo aerodinamico / viento / aleron (evitar cuando la escena niega la aerodinamica y habla del motor)
  const negAir = /\bno es la aerodinamica\b/.test(txt);
  const hasAir = !negAir && /\b(aleron|alerones|aerodinamic\w*|aire|viento|flujo|alas|turbulencia|presion)\b/.test(txt);
  const hasDownForce = !negAir && /\b(abajo|aplasta|asfalto|empuje|carga|techo|boca abajo|suelo|pega|pegado|pegars|peso|gravedad)\b/.test(txt);
  const hasUpLift = !negAir && /\b(eleva|elevarlo|despega|arriba|flota|sube al cielo|cohete)\b/.test(txt);

  if (hasAir && hasDownForce) {
    return {primary: 'airflow_down', withSpeed, withImpact};
  }
  if (hasAir && hasUpLift && !/\b(en lugar de elevar|al reves)\b/.test(txt)) {
    return {primary: 'airflow_up', withSpeed, withImpact};
  }
  if (hasAir || (!negAir && /\b(boca abajo|techo de un tunel)\b/.test(txt))) {
    return {primary: 'airflow_down', withSpeed, withImpact};
  }

  // 2. Caida / desplome / crisis / fatiga / grieta
  if (/\b(desplom\w*|caida|crisis|quiebra|colaps\w*|panico|tragedia|grieta|fatiga|perdida|cae\b|baja a)\b/.test(txt)) {
    return {primary: 'crash_drop', withSpeed: false, withImpact};
  }

  // 3. Crecimiento / ganancia / multiplicacion
  if (/\b(crece|crecimiento|gana|ganancia|multiplica|doble|triple|interes compuesto|victoria|exito|riqueza|semilla)\b/.test(txt)) {
    return {primary: 'growth_up', withSpeed: false, withImpact};
  }

  // 4. Foco en pieza mecanica / detalle clave / limite / ciencia (prioridad sobre speed si habla de motor/limite)
  if (/\b(limite|motor|aceite|combustible|clave|punto|detalle|culpable|curva|ventana|cerebro|regla|secreto|mito|origen|leccion|contraste|diseno)\b/.test(txt)) {
    return {primary: 'focus_reticle', withSpeed: false, withImpact};
  }

  // 5. Velocidad pura
  if (withSpeed) {
    return {primary: 'speed', withSpeed: false, withImpact};
  }

  return {primary: 'none', withSpeed: false, withImpact};
}

/** Flecha vectorial elegante apuntando en direccion vertical (dir: 1 abajo, -1 arriba). */
const ForceArrow: React.FC<{
  x: number;
  baseY: number;
  dir: 1 | -1;
  color: string;
  phase: number;
  frame: number;
}> = ({x, baseY, dir, color, phase, frame}) => {
  const cycle = ((frame + phase) % 36) / 36;
  const travel = interpolate(cycle, [0, 1], [-22, 34]) * dir;
  const opacity = interpolate(cycle, [0, 0.2, 0.72, 1], [0, 0.95, 0.9, 0]);
  const scale = interpolate(cycle, [0, 0.35, 1], [0.85, 1.04, 0.96]);
  const y = baseY + travel;
  const tipY = dir === 1 ? 46 : -46;
  const wingY = dir === 1 ? 18 : -18;
  const tailY = dir === 1 ? -34 : 34;

  return (
    <g transform={`translate(${x}, ${y}) scale(${scale})`} opacity={opacity}>
      <line
        x1={0}
        y1={tailY}
        x2={0}
        y2={tipY - dir * 10}
        stroke={color}
        strokeWidth={11}
        strokeLinecap="round"
      />
      <polygon
        points={`0,${tipY} -22,${wingY} 22,${wingY}`}
        fill={color}
      />
    </g>
  );
};

/** Lineas aerodinamicas fluidas + puntas de flecha animadas + vectores de fuerza. */
const AirflowDiagram: React.FC<{dir: 'down' | 'up'; frame: number; accent: string; win: string}> = ({
  dir,
  frame,
  accent,
  win,
}) => {
  const isDown = dir === 'down';
  const flowColor = '#38BDF8';
  const forceColor = isDown ? accent : win;
  const paths = isDown
    ? [
        'M -80 770 C 220 760, 420 680, 620 740 C 800 795, 960 890, 1180 940',
        'M -80 860 C 240 850, 440 770, 640 840 C 820 905, 980 990, 1180 1040',
        'M -80 960 C 260 950, 460 885, 660 945 C 830 995, 980 1075, 1180 1120',
        'M -80 1060 C 260 1055, 480 1005, 680 1055 C 860 1100, 990 1155, 1180 1190',
      ]
    : [
        'M -80 1130 C 220 1120, 430 1060, 630 980 C 820 905, 970 810, 1180 740',
        'M -80 1040 C 230 1030, 450 960, 650 880 C 830 810, 970 725, 1180 660',
        'M -80 950 C 240 935, 460 870, 660 800 C 830 740, 980 665, 1180 610',
      ];

  return (
    <g filter="url(#md-glow)">
      {/* Corrientes de aire animadas */}
      {paths.map((d, i) => {
        const dashOffset = -(frame * (16 + i * 2.5) + i * 95);
        return (
          <g key={i}>
            <path
              d={d}
              fill="none"
              stroke={flowColor}
              strokeWidth={7 - i * 0.7}
              strokeOpacity={0.28}
              strokeLinecap="round"
            />
            <path
              d={d}
              fill="none"
              stroke="#E0F2FE"
              strokeWidth={6 - i * 0.6}
              strokeDasharray="90 170 40 140"
              strokeDashoffset={dashOffset}
              strokeLinecap="round"
              strokeOpacity={0.92}
            />
          </g>
        );
      })}

      {/* Flechas de fuerza aerodinamica (downforce o lift) */}
      {[340, 540, 740].map((x, i) => (
        <ForceArrow
          key={x}
          x={x}
          baseY={isDown ? 660 : 1140}
          dir={isDown ? 1 : -1}
          color={forceColor}
          phase={i * 10}
          frame={frame}
        />
      ))}
    </g>
  );
};

/** Lineas de alta velocidad en los margenes laterales (sin tapar el centro). */
const SpeedStreaks: React.FC<{frame: number; color: string}> = ({frame, color}) => {
  const lanes = [
    {y: 650, len: 210, speed: 46, delay: 0, thick: 5},
    {y: 745, len: 165, speed: 58, delay: 11, thick: 4},
    {y: 865, len: 240, speed: 52, delay: 23, thick: 6},
    {y: 1020, len: 185, speed: 62, delay: 7, thick: 4},
    {y: 1135, len: 230, speed: 48, delay: 17, thick: 5},
    {y: 1215, len: 150, speed: 54, delay: 29, thick: 3.5},
  ];
  return (
    <g>
      {lanes.map((ln, idx) => {
        const x = ((frame * ln.speed + ln.delay * 55) % 1460) - 280;
        // Mas visibles en los laterales, mas sutiles al cruzar justo por el centro
        const distCenter = Math.abs(x + ln.len / 2 - 540) / 540;
        const opacity = interpolate(distCenter, [0, 0.35, 0.85, 1], [0.16, 0.36, 0.72, 0.15]);
        return (
          <line
            key={idx}
            x1={x}
            y1={ln.y}
            x2={x + ln.len}
            y2={ln.y}
            stroke={idx % 2 === 0 ? '#FFFFFF' : color}
            strokeWidth={ln.thick}
            strokeLinecap="round"
            opacity={opacity}
          />
        );
      })}
    </g>
  );
};

/** Chevrons verticales animados en los costados (caida o crecimiento). */
const TrendChevrons: React.FC<{dir: 'up' | 'down'; frame: number; color: string}> = ({dir, frame, color}) => {
  const isUp = dir === 'up';
  const cols = [125, 955];
  return (
    <g filter="url(#md-glow)">
      {cols.map((cx) =>
        [0, 1, 2].map((i) => {
          const cycle = ((frame + i * 12) % 36) / 36;
          const dy = interpolate(cycle, [0, 1], isUp ? [55, -55] : [-55, 55]);
          const op = interpolate(cycle, [0, 0.25, 0.75, 1], [0, 0.85, 0.85, 0]);
          const y = 890 + (i - 1) * 76 + dy;
          const d = isUp ? `M -28 14 L 0 -14 L 28 14` : `M -28 -14 L 0 14 L 28 -14`;
          return (
            <path
              key={`${cx}-${i}`}
              d={d}
              transform={`translate(${cx}, ${y})`}
              fill="none"
              stroke={color}
              strokeWidth={10}
              strokeLinecap="round"
              strokeLinejoin="round"
              opacity={op}
            />
          );
        }),
      )}
    </g>
  );
};

/** Reticula HUD de enfoque animado alrededor del objeto principal. */
const FocusReticle: React.FC<{frame: number; fps: number; color: string}> = ({frame, fps, color}) => {
  const lock = spring({frame: frame - 3, fps, config: {damping: 13, stiffness: 120}});
  const scale = interpolate(lock, [0, 1], [1.28, 1.0]);
  const breath = 1 + 0.025 * Math.sin(frame / 9);
  const rot = frame * 1.1;
  const cx = 540;
  const cy = 940;
  const r = 248;
  const b = 278;
  const arm = 44;

  return (
    <g transform={`translate(${cx}, ${cy}) scale(${scale * breath})`} opacity={Math.min(1, lock * 1.4)} filter="url(#md-glow)">
      {/* Aro exterior discontinuo girando suavemente */}
      <circle
        cx={0}
        cy={0}
        r={r}
        fill="none"
        stroke={color}
        strokeWidth={4}
        strokeDasharray="24 22"
        opacity={0.78}
        transform={`rotate(${rot})`}
      />
      {/* Aro interior sutil */}
      <circle cx={0} cy={0} r={r - 18} fill="none" stroke="#FFFFFF" strokeWidth={2} opacity={0.32} />
      {/* 4 escuadras de encuadre en las esquinas */}
      {[
        [-b, -b, 1, 1],
        [b, -b, -1, 1],
        [-b, b, 1, -1],
        [b, b, -1, -1],
      ].map(([x, y, sx, sy], idx) => (
        <path
          key={idx}
          d={`M ${x} ${y + sy * arm} L ${x} ${y} L ${x + sx * arm} ${y}`}
          fill="none"
          stroke={color}
          strokeWidth={7}
          strokeLinecap="round"
          strokeLinejoin="round"
          opacity={0.92}
        />
      ))}
    </g>
  );
};

/** Onda expansiva sincronizada con sfx="impact". */
const ImpactShockwave: React.FC<{frame: number; color: string}> = ({frame, color}) => {
  if (frame > 28) return null;
  const t = interpolate(frame, [0, 26], [0, 1], {extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  const r = interpolate(t, [0, 1], [80, 440]);
  const op = interpolate(t, [0, 0.15, 1], [0, 0.72, 0]);
  const sw = interpolate(t, [0, 1], [14, 2]);
  return (
    <circle
      cx={540}
      cy={940}
      r={r}
      fill="none"
      stroke={color}
      strokeWidth={sw}
      opacity={op}
      filter="url(#md-glow)"
    />
  );
};

export const MotionDiagram: React.FC<{scene: Scene; durationFrames: number}> = ({scene, durationFrames}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const palette = usePalette();
  const {primary, withSpeed, withImpact} = detectDiagram(scene);

  if (primary === 'none' && !withImpact) return null;

  const fadeIn = interpolate(frame, [0, 10], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const fadeOut = interpolate(frame, [Math.max(10, durationFrames - 10), durationFrames], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill style={{pointerEvents: 'none', opacity: fadeIn * fadeOut}}>
      <svg width={1080} height={1920} viewBox="0 0 1080 1920">
        <defs>
          <filter id="md-glow" x="-25%" y="-25%" width="150%" height="150%">
            <feGaussianBlur stdDeviation="5" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {(primary === 'speed' || withSpeed) && <SpeedStreaks frame={frame} color={palette.accent} />}
        {primary === 'airflow_down' && (
          <AirflowDiagram dir="down" frame={frame} accent={palette.accent} win={palette.win} />
        )}
        {primary === 'airflow_up' && (
          <AirflowDiagram dir="up" frame={frame} accent={palette.accent} win={palette.win} />
        )}
        {primary === 'crash_drop' && <TrendChevrons dir="down" frame={frame} color={palette.lose} />}
        {primary === 'growth_up' && <TrendChevrons dir="up" frame={frame} color={palette.win} />}
        {primary === 'focus_reticle' && <FocusReticle frame={frame} fps={fps} color={palette.accent} />}
        {withImpact && <ImpactShockwave frame={frame} color={palette.accent} />}
      </svg>
    </AbsoluteFill>
  );
};
