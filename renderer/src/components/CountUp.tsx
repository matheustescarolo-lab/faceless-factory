import React from 'react';
import {Easing, interpolate, useCurrentFrame} from 'remotion';
import {formatNumber} from '../theme';

export const useCount = (to: number, startFrame: number, frames: number, from = 0) => {
  const frame = useCurrentFrame();
  return interpolate(frame, [startFrame, startFrame + frames], [from, to], {
    extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic),
  });
};

export const CountUp: React.FC<{to: number; start?: number; frames?: number; decimals?: number; prefix?: string; suffix?: string; raw?: boolean; style?: React.CSSProperties}> =
  ({to, start = 0, frames = 40, decimals = 0, prefix = '', suffix = '', raw = false, style}) => {
    const v = useCount(to, start, frames, raw ? to : 0);
    const txt = raw ? v.toFixed(decimals) : formatNumber(v, decimals);
    return <span style={style}>{prefix}{txt}{suffix}</span>;
  };
