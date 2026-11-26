import React from 'react';
import {Composition, CalculateMetadataFunction} from 'remotion';
import {Main} from './Main';
import {VideoProps} from './types';

const defaultProps: VideoProps = {
  fps: 30,
  width: 1080,
  height: 1920,
  durationInFrames: 300,
  audio: null,
  title: 'Demo',
  brandHandle: '@faceless.factory',
  words: [
    {text: 'Esto', start: 0.2, end: 0.5},
    {text: 'es', start: 0.5, end: 0.7},
    {text: 'una', start: 0.7, end: 0.9},
    {text: 'demo', start: 0.9, end: 1.4},
  ],
  scenes: [
    {id: 's1', type: 'hook', visual_mode: 'ai_3d_scene', headline: 'EL PEOR MOMENTO PARA INVERTIR', narration: '', asset: 'character_shocked', start: 0, duration: 3, data: {}},
    {
      id: 's2', type: 'line_chart', visual_mode: 'full_chart', headline: 'MERCADO VS BANCO', narration: '', start: 3, duration: 4,
      data: {labels: ['2007', '2008', '2009', '2010'], prefix: '$', series: [
        {name: 'S&P 500', values: [10000, 6300, 7970, 9170], color: '#2EE59D'},
        {name: 'Banco', values: [10000, 10150, 10302, 10457], color: '#FF5A6E'},
      ]},
    },
    {id: 's3', type: 'stat', visual_mode: 'full_chart', headline: 'LA DIFERENCIA', narration: '', asset: 'money_stack', start: 7, duration: 3,
      data: {value: 212, prefix: '+', suffix: '%', decimals: 0, label: 'más que el banco'}},
  ],
};

const calculateMetadata: CalculateMetadataFunction<VideoProps> = ({props}) => ({
  durationInFrames: Math.max(1, Math.round(props.durationInFrames)),
  fps: props.fps,
  width: props.width,
  height: props.height,
});

export const RemotionRoot: React.FC = () => (
  <Composition
    id="Main"
    component={Main}
    durationInFrames={defaultProps.durationInFrames}
    fps={30}
    width={1080}
    height={1920}
    defaultProps={defaultProps}
    calculateMetadata={calculateMetadata}
  />
);
