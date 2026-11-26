export type Word = {text: string; start: number; end: number};

export type SceneType = 'scene3d' | 'hook' | 'line_chart' | 'bar_chart' | 'stat' | 'icons' | 'cta';
export type VisualMode = 'ai_3d_scene' | 'full_chart';
export type CameraMotion = 'zoom_in' | 'zoom_out' | 'pan_left' | 'pan_right' | 'pan_up' | 'pan_down';
export type OverlayType = 'none' | 'stat' | 'year' | 'text';
export type Sfx = 'whoosh' | 'pop' | 'ding' | 'impact' | 'riser' | 'none';

// index = posicion en labels/values (el valle del evento)
export type EventMarker = {index: number; year: number; label: string; color: string; drawdown_pct?: number; value_a?: number};

export type Series = {name: string; values: number[]; color: string};
export type Bar = {label: string; value: number; color: string};

export type StatData = {value: number; prefix?: string; suffix?: string; decimals?: number; label?: string; raw?: boolean; metric?: string};

export type SceneData = {
  // line_chart
  labels?: string[];
  series?: Series[];
  event_markers?: EventMarker[];
  reveal_from?: number; // indice desde donde se dibuja en esta escena
  focus_index?: number; // indice hasta donde se dibuja (evento destacado)
  source?: string; // nota de fuente bajo la grafica
  // bar_chart
  bars?: Bar[];
  // stat
  value?: number;
  decimals?: number;
  label?: string;
  raw?: boolean;
  // compartidos
  prefix?: string;
  suffix?: string;
  // icons (legado)
  items?: {icon: string; text: string}[];
};

export type Scene = {
  id: string;
  type: SceneType;
  visual_mode: VisualMode;
  imagePath?: string; // relativo a public/ (render.mjs lo copia como work/scenes/x.jpg)
  headline: string;
  narration: string;
  asset?: string | null;
  start: number; // segundos
  duration: number; // segundos
  audio_start?: number; // inicio de la voz de esta escena (s)
  audio_dur?: number;
  camera_motion?: CameraMotion;
  overlay_type?: OverlayType;
  overlay_data?: StatData & {text?: string};
  sfx?: Sfx;
  data: SceneData;
};

export type VideoProps = {
  fps: number;
  width: number;
  height: number;
  durationInFrames: number;
  audio: string | null; // ruta relativa a public/
  music?: string | null; // ruta relativa a public/
  musicVolume?: number;
  title: string;
  brandHandle: string;
  scenes: Scene[];
  words: Word[];
};
