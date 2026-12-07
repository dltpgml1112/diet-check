import type { Verdict } from '@/lib/review/types';

const PATHS = {
  ALIGNED: 'M3.5 8.4l3 3 6-6.6',
  OVERREACH: 'M2.5 8h11M10 4.5L13.5 8 10 11.5M6 4.5L2.5 8 6 11.5',
  HOLD: 'M5.8 4v8M10.2 4v8',
  search: 'M7 12A5 5 0 1 0 7 2a5 5 0 0 0 0 10zM10.8 10.8L14 14',
  open: 'M6 3H3v10h10v-3M9 3h4v4M13 3L7.5 8.5',
  close: 'M4 4l8 8M12 4l-8 8',
  next: 'M6 3.5L10.5 8 6 12.5',
  prev: 'M10 3.5L5.5 8 10 12.5',
  photo: 'M2.5 4.5h11v8h-11zM5 7.2h.01M4 11l3-2.6 2 1.6 2-1.8 2 1.8',
  pencil: 'M3 13l.6-2.8L10.9 2.9l2.2 2.2-7.3 7.3zM9.4 4.4l2.2 2.2',
  plus: 'M8 3.5v9M3.5 8h9',
  camera: 'M2.5 5h2.4l1.2-1.8h3.8L11.1 5h2.4v7.8h-11zM8 11a2.3 2.3 0 1 0 0-4.6A2.3 2.3 0 0 0 8 11z',
  copy: 'M5.5 5.5h7v7h-7zM3.5 10.5v-7h7',
} as const;

export function Icon({ name, size = 16 }: { name: keyof typeof PATHS; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}

export function VerdictIcon({ verdict, size }: { verdict: Verdict; size?: number }) {
  return <Icon name={verdict} size={size} />;
}
