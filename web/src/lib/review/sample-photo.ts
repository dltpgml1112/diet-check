import type { Quad } from './photo';

/**
 * 첫 화면에 보이는 예시 사진과 그 위에 얹을 표시.
 * 자리는 이 사진을 `/api/v1/photos` 에 넣어 받은 좌표이고, 판정은 이 사진을 검토했을 때 나오는 결과와 같다.
 */
export const SAMPLE_PHOTO = { src: '/samples/banaba.jpg', width: 1303, height: 1738 };

const row = (left: number, top: number, right: number, bottom: number): Quad => [
  [left, top],
  [right, top],
  [right, bottom],
  [left, bottom],
];

export const SAMPLE_MARKS = [
  { verdict: 'OVERREACH', quads: [row(0.1259, 0.1962, 0.5625, 0.2595), row(0.1259, 0.2565, 0.6301, 0.3187)] },
  { verdict: 'OVERREACH', quads: [row(0.1282, 0.3861, 0.2824, 0.4264), row(0.1259, 0.422, 0.4958, 0.5622)] },
  { verdict: 'ALIGNED', quads: [row(0.1374, 0.6329, 0.6032, 0.6611)] },
  { verdict: 'OVERREACH', quads: [row(0.1374, 0.6766, 0.5042, 0.7048)] },
  { verdict: 'HOLD', quads: [row(0.1374, 0.7198, 0.3937, 0.7474)] },
] as const;
