// Logica pura de maquetacion de graficas (sin React) para poder probarla aparte.

export type Box = {x: number; y: number; w: number; h: number};

const overlap = (a: Box, b: Box, pad = 0) =>
  a.x < b.x + b.w + pad && a.x + a.w + pad > b.x && a.y < b.y + b.h + pad && a.y + a.h + pad > b.y;

/**
 * Elige las etiquetas del eje X: maximo `maxLabels`, separacion minima `minGap` px,
 * siempre la primera y la ultima, y de preferencia años "redondos" (multiplos de 2, 5, 10...).
 */
export const pickXTicks = (
  labels: string[], from: number, to: number, xOf: (i: number) => number, minGap = 135, maxLabels = 5,
): number[] => {
  if (to <= from) return [from];
  const span = xOf(to) - xOf(from);
  if (span < minGap) return [to];
  const numeric = labels.every((l) => /^\d+$/.test(l));
  const pxPerIdx = span / (to - from);
  for (const step of [1, 2, 5, 10, 20, 25, 50, 100]) {
    if (step * pxPerIdx < minGap && step < 100) continue; // paso regular que ya respeta la separacion
    const out = [from];
    for (let i = from + 1; i < to; i++) {
      const round = numeric ? Number(labels[i]) % step === 0 : (i - from) % step === 0;
      if (!round) continue;
      if (xOf(i) - xOf(out[out.length - 1]) >= minGap && xOf(to) - xOf(i) >= minGap) out.push(i);
    }
    out.push(to);
    if (out.length <= maxLabels) return out;
  }
  return [from, to];
};

/** Ticks "bonitos" para el eje Y (1, 2, 2.5, 5 x 10^n). */
export const niceTicks = (min: number, max: number, count = 4): number[] => {
  const range = Math.max(1e-9, max - min);
  const raw = range / count;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const start = Math.floor(min / step) * step;
  const out: number[] = [];
  for (let v = start; v <= max + step * 0.001; v += step) out.push(Number(v.toFixed(6)));
  return out;
};

export type CalloutIn = {id: string; px: number; py: number; w: number; h: number};
export type CalloutOut = CalloutIn & {box: Box; above: boolean};

/**
 * Coloca callouts sin colisiones: prueba carriles arriba/abajo del punto, evita salir del area,
 * chocar con otros callouts o tapar las lineas (polilineas). Si nada cabe, usa el de menor choque.
 */
export const layoutCallouts = (
  items: CalloutIn[], area: Box, lines: [number, number][][], gap = 14, lanes = 6,
): CalloutOut[] => {
  const placed: CalloutOut[] = [];
  const hitsLine = (b: Box) => {
    let n = 0;
    for (const pts of lines) {
      for (let k = 0; k < pts.length - 1; k++) {
        const [x1, y1] = pts[k];
        const [x2, y2] = pts[k + 1];
        if (Math.max(x1, x2) < b.x - 6 || Math.min(x1, x2) > b.x + b.w + 6) continue;
        for (let s = 0; s <= 8; s++) {
          const x = x1 + ((x2 - x1) * s) / 8;
          const y = y1 + ((y2 - y1) * s) / 8;
          if (x >= b.x - 6 && x <= b.x + b.w + 6 && y >= b.y - 8 && y <= b.y + b.h + 8) n++;
        }
      }
    }
    return n;
  };
  const clampX = (x: number, w: number) => Math.min(area.x + area.w - w, Math.max(area.x, x));
  const clampY = (y: number, h: number) => Math.min(area.y + area.h - h, Math.max(area.y, y));
  for (const it of [...items].sort((a, b) => a.px - b.px)) {
    let best: {box: Box; above: boolean; cost: number} | null = null;
    // candidatos: carriles arriba/abajo x alineacion centrada/izquierda/derecha (siempre dentro del area)
    for (let lane = 0; lane < lanes && !(best && best.cost < 20); lane++) {
      for (const above of [true, false]) {
        for (const [ai, ax] of [[0, it.px - it.w / 2], [1, it.px - it.w + 24], [2, it.px - 24]] as [number, number][]) {
          const off = 34 + lane * (it.h + gap);
          const y = clampY(above ? it.py - off - it.h : it.py + off, it.h);
          const box = {x: clampX(ax, it.w), y, w: it.w, h: it.h};
          const collide = placed.some((p) => overlap(p.box, box, gap));
          let cost = lane * 3 + (above ? 0 : 1) + ai;
          cost += collide ? 10000 : 0;
          cost += hitsLine(box) * 30;
          if (Math.abs(box.y + (above ? box.h : 0) - it.py) < 10 && box.y <= it.py && box.y + box.h >= it.py) cost += 60; // tapa su punto
          if (!best || cost < best.cost) best = {box, above: box.y + box.h / 2 < it.py, cost};
        }
      }
    }
    placed.push({...it, box: best!.box, above: best!.above});
  }
  return placed;
};

/** Geometria completa de un cuadro de la grafica (la usan LineChart.tsx y las pruebas). */
export type ChartInput<M extends {index: number; label: string}> = {
  labels: string[]; series: {values: number[]}[]; markers: M[];
  from: number; to: number; last: number; hasFocus: boolean;
};
export type ChartGeom = {padL: number; padT: number; plotW: number; plotH: number; minSpan: number; minGap: number; maxLabels: number; calloutFont: number};

export const chartFrame = <M extends {index: number; label: string}>(c: ChartInput<M>, p: number, g: ChartGeom) => {
  const pos = c.from + (c.to - c.from) * p;
  const xEndA = Math.min(c.last, Math.max(c.from, g.minSpan));
  const xEndB = Math.min(c.last, Math.max(c.to, g.minSpan));
  const xEnd = xEndA + (xEndB - xEndA) * p;
  const x = (i: number) => g.padL + (i / xEnd) * g.plotW;
  const valueAt = (vals: number[], q: number) => {
    const k = Math.min(Math.floor(q), vals.length - 1);
    if (k >= vals.length - 1) return vals[vals.length - 1];
    return vals[k] + (vals[k + 1] - vals[k]) * (q - k);
  };
  const visible: number[] = [];
  c.series.forEach((s) => {
    for (let i = 0; i <= Math.min(Math.floor(pos), s.values.length - 1); i++) visible.push(s.values[i]);
    visible.push(valueAt(s.values, pos));
  });
  const vMin = Math.min(0, ...visible);
  const yMax = Math.max(1, ...visible) * 1.14;
  const y = (v: number) => g.padT + (1 - (v - vMin) / (yMax - vMin)) * g.plotH;
  const lines = c.series.map((s) => {
    const pts: [number, number][] = [];
    const k = Math.floor(pos);
    for (let i = 0; i <= Math.min(k, s.values.length - 1); i++) pts.push([x(i), y(s.values[i])]);
    if (k < s.values.length - 1 && pos > k) pts.push([x(pos), y(valueAt(s.values, pos))]);
    return pts;
  });
  const xticks = pickXTicks(c.labels, 0, Math.max(1, Math.floor(xEnd + 1e-6)), x, g.minGap, g.maxLabels);
  const yticks = niceTicks(vMin, yMax, 4).filter((v) => v <= yMax && v >= vMin);
  const focus = c.hasFocus ? [...c.markers].reverse().find((m) => m.index <= c.to + 1e-6) : undefined;
  const shown = c.markers.filter((m) => m.index <= pos + 1e-6 && m.index <= xEnd + 1e-6);
  const base = c.series[0]?.values ?? [];
  const callouts = layoutCallouts(
    shown.map((m) => {
      const fs = m === focus ? g.calloutFont + 4 : g.calloutFont;
      return {id: `${m.index}`, px: x(m.index), py: y(base[m.index] ?? 0), w: Math.round(m.label.length * fs * 0.64 + 36), h: fs + 26};
    }),
    {x: g.padL, y: g.padT, w: g.plotW, h: g.plotH},
    lines,
  );
  return {pos, xEnd, x, y, vMin, yMax, lines, xticks, yticks, focus, shown, callouts, valueAt};
};

export const boxesOverlap = overlap;
