'use client';

import Image from 'next/image';
import { useRouter } from 'next/navigation';
import { useEffect, useMemo, useRef, useState, type DragEvent, type FormEvent, type ReactNode } from 'react';
import { createReview, messageOf, newKey, readPhoto, RequestFailed } from '@/lib/review/client';
import { VERDICT_SHORT } from '@/lib/review/labels';
import { composeAd, shrink, type ReadLine, type Shot } from '@/lib/review/photo';
import { savePhotos } from '@/lib/review/photo-store';
import { SAMPLE_MARKS, SAMPLE_PHOTO } from '@/lib/review/sample-photo';
import { useImageUrls } from './ad-photo';
import { Icon } from './icons';
import { Ink } from './ink';
import styles from './capture.module.css';

const MAX_PHRASES = 20;

interface Item {
  id: number;
  photo: number;
  text: string;
  picked: boolean;
  lines: ReadLine[];
}

/**
 * 첫 화면. 찍거나 고른 사진에서 문구를 읽고, 사람이 고른 문구로 검수를 만든다.
 * 사진이 없을 때는 `children`(글로 넣기, 예시)을 같이 보인다.
 */
export function Capture({ children }: { children: ReactNode }) {
  const router = useRouter();
  const camera = useRef<HTMLInputElement>(null);
  const album = useRef<HTMLInputElement>(null);
  const [shots, setShots] = useState<Shot[]>([]);
  const [items, setItems] = useState<Item[]>([]);
  const [reading, setReading] = useState<number | null>(null);
  const [product, setProduct] = useState('');
  const [company, setCompany] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const [over, setOver] = useState(false);
  const saved = useRef({ content: '', key: '' });
  const nextId = useRef(1);

  async function read(files: Blob[]) {
    setError('');
    let at = shots.length;
    for (const file of files.slice(0, 4)) {
      let shot: Shot;
      try {
        shot = await shrink(file);
      } catch {
        setError('사진을 열지 못했습니다. JPG나 PNG 사진으로 다시 골라 주세요.');
        continue;
      }
      const photo = at++;
      setShots((now) => [...now, shot]);
      setReading(photo);
      try {
        const found = await readPhoto(shot.image);
        setItems((now) => [...now, ...found.phrases.map((p) => ({ ...p, id: nextId.current++, photo }))]);
        setProduct((now) => now || found.product_query);
        setCompany((now) => now || found.company);
      } catch (e) {
        setError(messageOf(e));
        // 글자가 없는 사진이면 사진은 두고 직접 적게 한다. 그 밖의 실패는 처음으로 돌아가 다시 찍는다.
        if (!(e instanceof RequestFailed && e.detail.code === 'NO_TEXT')) {
          setShots((now) => now.slice(0, -1));
          at--;
        }
      }
    }
    setReading(null);
  }

  function choose(input: HTMLInputElement) {
    const files = [...(input.files ?? [])];
    input.value = '';
    if (files.length) void read(files);
  }

  async function openSample() {
    const response = await fetch(SAMPLE_PHOTO.src);
    await read([await response.blob()]);
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    const files = [...event.dataTransfer.files].filter((file) => file.type.startsWith('image/'));
    if (files.length) void read(files);
  }

  function reset() {
    setShots([]);
    setItems([]);
    setProduct('');
    setCompany('');
    setError('');
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const ad = composeAd(items.filter((item) => item.picked));
    const body = { product_query: product.trim(), company: company.trim(), ad_text: ad.text };
    const content = JSON.stringify(body);
    if (saved.current.content !== content) saved.current = { content, key: newKey() };
    setSending(true);
    setError('');
    try {
      const review = await createReview({ ...body, idempotency_key: saved.current.key });
      await savePhotos(review.id, { shots, placed: ad.placed });
      router.push(`/reviews/${review.id}`);
    } catch (e) {
      setError(messageOf(e));
      setSending(false);
    }
  }

  const inputs = (
    <>
      <input
        ref={camera}
        type="file"
        accept="image/*"
        capture="environment"
        hidden
        onChange={(e) => choose(e.target)}
      />
      <input
        ref={album}
        type="file"
        accept="image/*"
        multiple
        hidden
        data-testid="album"
        onChange={(e) => choose(e.target)}
      />
    </>
  );

  if (shots.length > 0) {
    return (
      <main className={styles.work}>
        {inputs}
        <Shots
          shots={shots}
          items={items}
          reading={reading}
          onToggle={(id) => update(id, (i) => ({ picked: !i.picked }))}
        />
        {reading !== null && items.length === 0 ? (
          <section className={`${styles.panel} ${styles.reading}`} aria-live="polite">
            <Image src="/checky/scan.webp" alt="" width={249} height={360} priority />
            <div>
              <h1>광고 글자를 읽고 있습니다</h1>
              <p>사진은 글자를 읽은 뒤 서버에 남기지 않습니다.</p>
            </div>
          </section>
        ) : (
          <form className={styles.panel} onSubmit={submit}>
            {panel()}
          </form>
        )}
      </main>
    );
  }

  return (
    <main>
      {inputs}
      <section
        className={styles.stage}
        data-over={over}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
      >
        <div className={`page ${styles.row}`}>
          <div className={styles.copy}>
            <h1>광고를 찍어 보세요</h1>
            <p>식약처 인정보다 세게 말한 곳을 짚어 줍니다.</p>
          </div>
          <Finder />
          <div className={styles.controls}>
            <button type="button" className={styles.side} onClick={() => album.current?.click()}>
              <Icon name="photo" size={24} />
              앨범
            </button>
            <button type="button" className={styles.shutter} onClick={() => camera.current?.click()}>
              <Icon name="camera" size={30} />
              <span>광고 찍기</span>
            </button>
            <a className={styles.side} href="#text">
              <Icon name="pencil" size={24} />
              글로 넣기
            </a>
          </div>
          <div className={styles.sub}>
            {error && (
              <p className={styles.error} role="alert">
                {error}
              </p>
            )}
            <button type="button" className={styles.sample} onClick={openSample}>
              광고가 없으면 예시 사진으로 해 보기
              <Icon name="next" />
            </button>
          </div>
        </div>
      </section>
      {children}
    </main>
  );

  function update(id: number, change: (item: Item) => Partial<Item>) {
    setItems((now) => now.map((item) => (item.id === id ? { ...item, ...change(item) } : item)));
  }

  function panel() {
    const picked = items.filter((item) => item.picked);
    const names = items.filter((item) => !item.picked && item.text.length > 2 && item.text.length <= 24).slice(0, 4);
    return (
      <>
        <header className={styles.lead}>
          <Image src={picked.length ? '/checky/idle.webp' : '/checky/unsure.webp'} alt="" width={315} height={360} />
          <div>
            <h1>{picked.length ? `문구 ${picked.length}개를 골랐습니다` : '검토할 문구를 골라 주세요'}</h1>
            <p>사진에서 문구를 누르면 넣거나 뺄 수 있습니다. 잘못 읽은 글자는 아래에서 고치세요.</p>
          </div>
        </header>

        <div className={styles.names}>
          <label className="field">
            <span>제품명</span>
            <input
              value={product}
              onChange={(e) => setProduct(e.target.value)}
              maxLength={120}
              required
              placeholder="포장에 적힌 이름"
            />
          </label>
          <label className="field">
            <span>제조사 (선택)</span>
            <input
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              maxLength={120}
              placeholder="포장 뒷면"
            />
          </label>
          {!product && names.length > 0 && (
            <p className={styles.guess}>
              사진에서 고르기
              {names.map((item) => (
                <button key={item.id} type="button" onClick={() => setProduct(item.text)}>
                  {item.text}
                </button>
              ))}
            </p>
          )}
        </div>

        <ul className={styles.phrases} aria-label="검토할 문구">
          {picked.map((item) => (
            <li key={item.id}>
              <textarea
                value={item.text}
                rows={1}
                maxLength={200}
                aria-label="광고 문구"
                autoFocus={item.text === ''}
                onChange={(e) => update(item.id, () => ({ text: e.target.value.replace(/\n/g, ' ') }))}
              />
              <button type="button" onClick={() => update(item.id, () => ({ picked: false }))}>
                <Icon name="close" />
                <span className="sr-only">‘{item.text}’ 빼기</span>
              </button>
            </li>
          ))}
        </ul>
        <div className={styles.more}>
          <button
            type="button"
            className="btn small"
            disabled={reading !== null}
            onClick={() => camera.current?.click()}
          >
            <Icon name="camera" />
            {reading !== null ? '사진을 읽는 중' : '사진 더 찍기'}
          </button>
          <button
            type="button"
            className="btn small"
            onClick={() =>
              setItems((now) => [...now, { id: nextId.current++, photo: 0, text: '', picked: true, lines: [] }])
            }
          >
            <Icon name="plus" />
            문구 직접 적기
          </button>
          <button type="button" className={styles.again} onClick={reset}>
            다시 찍기
          </button>
        </div>

        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <div className={styles.go}>
          <button
            className="btn primary"
            disabled={sending || reading !== null || picked.length === 0 || picked.length > MAX_PHRASES}
          >
            {picked.length > MAX_PHRASES
              ? `문구는 ${MAX_PHRASES}개까지 검토합니다`
              : sending
                ? '제품을 찾는 중'
                : '제품 확인하기'}
          </button>
        </div>
      </>
    );
  }
}

/** 카메라 화면처럼 보이는 틀. 서비스가 하는 일을 예시 사진 한 장으로 보인다. */
function Finder() {
  return (
    <figure className={styles.finder}>
      <div className={styles.lens}>
        <div className={styles.scene} style={{ aspectRatio: `${SAMPLE_PHOTO.width} / ${SAMPLE_PHOTO.height}` }}>
          <Image
            src={SAMPLE_PHOTO.src}
            alt="매장에 놓인 바나바잎 추출물 광고"
            fill
            priority
            sizes="(max-width: 900px) 100vw, 480px"
          />
          <Ink marks={SAMPLE_MARKS.map((mark, i) => ({ key: i, tone: mark.verdict, quads: [...mark.quads] }))} />
          {SAMPLE_MARKS.map((mark, i) => {
            const last = mark.quads[mark.quads.length - 1];
            return (
              <span
                key={i}
                className={styles.tag}
                data-verdict={mark.verdict}
                style={{
                  left: `${last[1][0] * 100}%`,
                  top: `${((last[1][1] + last[2][1]) / 2) * 100}%`,
                  animationDelay: `${0.3 + i * 0.11}s`,
                }}
              >
                {VERDICT_SHORT[mark.verdict]}
              </span>
            );
          })}
        </div>
      </div>
      <i className={styles.corners} />
      <Image className={styles.checky} src="/checky/idle.webp" alt="" width={315} height={360} priority />
    </figure>
  );
}

function Shots(props: { shots: Shot[]; items: Item[]; reading: number | null; onToggle: (id: number) => void }) {
  const { shots, items, reading } = props;
  const images = useMemo(() => shots.map((shot) => shot.image), [shots]);
  const urls = useImageUrls(images);
  const strip = useRef<HTMLDivElement>(null);

  // 새로 찍은 사진이 보이게 넘긴다.
  useEffect(() => {
    strip.current?.lastElementChild?.scrollIntoView({ block: 'nearest', inline: 'center' });
  }, [shots.length]);

  return (
    <div ref={strip} className={styles.strip}>
      {shots.map((shot, at) => {
        const here = items.filter((item) => item.photo === at && item.lines.length > 0);
        return (
          <figure key={at} className={styles.shot}>
            <div className={styles.scene} style={{ aspectRatio: `${shot.width} / ${shot.height}` }}>
              {/* eslint-disable-next-line @next/next/no-img-element -- 방금 찍은 사진이라 이미지 서버를 거치지 않는다. */}
              {urls[at] && <img src={urls[at]} alt={`찍은 광고 사진 ${at + 1}`} />}
              <Ink
                marks={here.map((item) => ({
                  key: `${item.id}-${item.picked}`,
                  tone: item.picked ? 'PICKED' : 'PLAIN',
                  quads: item.lines.map((line) => line.quad),
                }))}
              />
              <svg className={styles.touch} viewBox="0 0 1 1" preserveAspectRatio="none">
                {here.map((item) => (
                  <g
                    key={item.id}
                    role="checkbox"
                    tabIndex={0}
                    aria-checked={item.picked}
                    aria-label={item.text}
                    onClick={() => props.onToggle(item.id)}
                    onKeyDown={(e) => {
                      if (e.key !== 'Enter' && e.key !== ' ') return;
                      e.preventDefault();
                      props.onToggle(item.id);
                    }}
                  >
                    {item.lines.map((line, i) => (
                      <polygon key={i} points={line.quad.map(([x, y]) => `${x},${y}`).join(' ')} />
                    ))}
                  </g>
                ))}
              </svg>
              {reading === at && <i className={styles.scan} />}
            </div>
          </figure>
        );
      })}
    </div>
  );
}
