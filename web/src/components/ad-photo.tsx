'use client';

import { useEffect, useMemo, useState, useSyncExternalStore } from 'react';
import { VERDICT_LABEL } from '@/lib/review/labels';
import { bounds, markFor, type AdPhotos, type Mark } from '@/lib/review/photo';
import { loadPhotos, recentPhotos } from '@/lib/review/photo-store';
import type { Claim } from '@/lib/review/types';
import { VerdictIcon } from './icons';
import { Ink, type InkMark } from './ink';
import styles from './ad-photo.module.css';

/** 이 기기에서 찍은 검수면 사진을 꺼내 온다. 다른 기기에서 만든 검수는 글로만 본다. */
export function useAdPhotos(reviewId: string): AdPhotos | null {
  const [loaded, setLoaded] = useState<AdPhotos | null>(null);
  const instant = useSyncExternalStore(
    () => () => undefined,
    () => recentPhotos(reviewId),
    () => null,
  );
  useEffect(() => {
    let left = false;
    void loadPhotos(reviewId).then((photos) => !left && setLoaded(photos));
    return () => {
      left = true;
    };
  }, [reviewId]);
  return instant ?? loaded;
}

export function useImageUrls(images: Blob[]): string[] {
  const [urls, setUrls] = useState<string[]>([]);
  useEffect(() => {
    const made = images.map((image) => URL.createObjectURL(image));
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 주소는 브라우저 자원이라 만들고 지우는 짝이 여기 있어야 한다.
    setUrls(made);
    return () => made.forEach((url) => URL.revokeObjectURL(url));
  }, [images]);
  return urls;
}

interface Props {
  adText: string;
  photos: AdPhotos;
  claims?: Claim[];
  active?: number | null;
  onPick?: (order: number) => void;
  scanning?: boolean;
}

/** 찍은 광고 사진. 판정이 나오면 문구 자리에 바로 칠하고, 누르면 그 문구의 근거가 열린다. */
export function AdPhoto({ adText, photos, claims, active, onPick, scanning = false }: Props) {
  const images = useMemo(() => photos.shots.map((shot) => shot.image), [photos]);
  const urls = useImageUrls(images);
  const placed = (claims ?? []).flatMap((claim) => {
    const mark = markFor(adText, photos.placed, claim.start, claim.end);
    return mark ? [{ claim, mark }] : [];
  });

  const unplaced = (claims ?? []).filter((claim) => !placed.some((p) => p.claim === claim));

  return (
    <div className={styles.stack}>
      {photos.shots.map((shot, at) => {
        const here = placed.filter(({ mark }) => mark.photo === at);
        const marks: InkMark[] = claims
          ? here.map(({ claim, mark }) => ({
              key: claim.id,
              tone: claim.verdict,
              quads: mark.quads,
              strong: phraseMark(adText, photos, claim)?.quads,
              active: claim.order === active,
            }))
          : photos.placed
              .filter((p) => p.photo === at)
              .map((p) => ({ key: p.start, tone: 'PICKED', quads: p.lines.map((line) => line.quad) }));
        return (
          <figure key={at} className={styles.photo} style={{ aspectRatio: `${shot.width} / ${shot.height}` }}>
            {/* eslint-disable-next-line @next/next/no-img-element -- 기기에만 있는 사진이라 이미지 서버를 거치지 않는다. */}
            {urls[at] && <img src={urls[at]} alt={`검토한 광고 사진 ${at + 1}`} />}
            <Ink marks={marks} dim={here.some(({ claim }) => claim.order === active)} />
            {here.map(({ claim, mark }) => (
              <MarkButton key={claim.id} claim={claim} mark={mark} active={claim.order === active} onPick={onPick} />
            ))}
            {scanning && <i className={styles.scan} />}
          </figure>
        );
      })}
      {unplaced.length > 0 && (
        <ul className={styles.typed} aria-label="직접 적은 문구">
          {unplaced.map((claim) => (
            <li key={claim.id}>
              <button
                type="button"
                data-mark={claim.order}
                data-verdict={claim.verdict}
                data-thread={claim.order === active ? 'from' : undefined}
                aria-pressed={claim.order === active}
                onClick={() => onPick?.(claim.order)}
              >
                <VerdictIcon verdict={claim.verdict} size={14} />
                <span className="sr-only">{VERDICT_LABEL[claim.verdict]}: </span>
                {claim.text}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function MarkButton(props: { claim: Claim; mark: Mark; active: boolean; onPick?: (order: number) => void }) {
  const { claim, active } = props;
  const area = bounds(props.mark.quads);
  return (
    <button
      type="button"
      className={styles.mark}
      data-mark={claim.order}
      data-verdict={claim.verdict}
      data-thread={active ? 'from' : undefined}
      aria-pressed={active}
      aria-label={`${VERDICT_LABEL[claim.verdict]}: ${claim.text}`}
      onClick={() => props.onPick?.(claim.order)}
      style={{
        left: `${area.left * 100}%`,
        top: `${area.top * 100}%`,
        width: `${area.width * 100}%`,
        height: `${area.height * 100}%`,
      }}
    >
      <span>
        <VerdictIcon verdict={claim.verdict} size={14} />
      </span>
    </button>
  );
}

function phraseMark(adText: string, photos: AdPhotos, claim: Claim): Mark | null {
  const at = claim.phrase ? claim.text.indexOf(claim.phrase) : -1;
  if (at < 0 || claim.phrase.length === claim.text.length) return null;
  return markFor(adText, photos.placed, claim.start + at, claim.start + at + claim.phrase.length);
}
