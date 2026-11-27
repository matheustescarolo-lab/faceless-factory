import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {usePalette} from '../theme';

const Cube: React.FC<{size: number; x: number; y: number; color: string; speed: number; phase: number}> = ({size, x, y, color, speed, phase}) => {
  const frame = useCurrentFrame();
  const rot = frame * speed + phase;
  const bob = Math.sin((frame + phase * 10) / 40) * 30;
  const face = (transform: string, shadeAmt: number): React.CSSProperties => ({
    position: 'absolute', width: size, height: size, transform,
    background: color, filter: `brightness(${shadeAmt})`,
    border: `${Math.max(2, size / 22)}px solid rgba(0,0,0,0.25)`, boxSizing: 'border-box',
  });
  const h = size / 2;
  return (
    <div style={{position: 'absolute', left: x, top: y + bob, width: size, height: size, perspective: 1200, opacity: 0.85}}>
      <div style={{width: size, height: size, position: 'relative', transformStyle: 'preserve-3d',
        transform: `rotateX(${-25 + Math.sin(rot / 50) * 10}deg) rotateY(${rot}deg)`}}>
        <div style={face(`translateZ(${h}px)`, 1)} />
        <div style={face(`rotateY(180deg) translateZ(${h}px)`, 0.7)} />
        <div style={face(`rotateY(90deg) translateZ(${h}px)`, 0.8)} />
        <div style={face(`rotateY(-90deg) translateZ(${h}px)`, 0.85)} />
        <div style={face(`rotateX(90deg) translateZ(${h}px)`, 1.2)} />
        <div style={face(`rotateX(-90deg) translateZ(${h}px)`, 0.6)} />
      </div>
    </div>
  );
};

export const Background: React.FC = () => {
  const frame = useCurrentFrame();
  const palette = usePalette();
  const shift = (frame * 4) % 120;
  const hue = interpolate(Math.sin(frame / 90), [-1, 1], [-10, 10]);
  return (
    <AbsoluteFill style={{background: `linear-gradient(180deg, ${palette.bgTop} 0%, ${palette.bgBottom} 100%)`, overflow: 'hidden'}}>
      <AbsoluteFill style={{filter: `hue-rotate(${hue}deg)`}}>
        {/* suelo 3D en cuadricula */}
        <div style={{position: 'absolute', left: -1080, right: -1080, bottom: -300, height: 1300, perspective: 900, perspectiveOrigin: '50% 0%'}}>
          <div style={{
            position: 'absolute', inset: 0, transform: 'rotateX(68deg)', transformOrigin: '50% 0%',
            backgroundImage: `linear-gradient(${palette.gridColor} 3px, transparent 3px), linear-gradient(90deg, ${palette.gridColor} 3px, transparent 3px)`,
            backgroundSize: '120px 120px', backgroundPosition: `0px ${shift}px`,
          }} />
        </div>
        <div style={{position: 'absolute', left: 0, right: 0, top: 0, height: 1100,
          background: `linear-gradient(180deg, ${palette.bgTop} 55%, transparent 100%)`, opacity: 0.6}} />
        {/* brillo central */}
        <div style={{position: 'absolute', left: 140, top: 520, width: 800, height: 800, borderRadius: '50%',
          background: `radial-gradient(circle, ${palette.glowColor} 0%, transparent 65%)`}} />
      </AbsoluteFill>
      <Cube size={90} x={70} y={120} color={palette.cubeColors[0]} speed={0.9} phase={0} />
      <Cube size={60} x={930} y={150} color={palette.cubeColors[1]} speed={-1.2} phase={40} />
      <Cube size={70} x={920} y={1650} color={palette.cubeColors[2]} speed={1.1} phase={90} />
      <Cube size={50} x={70} y={1700} color={palette.cubeColors[3]} speed={-0.8} phase={130} />
    </AbsoluteFill>
  );
};
