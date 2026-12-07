import type { PhotoReading } from './photo';
import type { ApiError, Decision, Method, Review, Step, Verdict } from './types';

export class RequestFailed extends Error {
  constructor(
    readonly detail: ApiError,
    readonly status: number,
  ) {
    super(detail.message);
  }
}

/** 같은 내용을 다시 보내도 한 번만 저장되게 하는 키. */
export function newKey(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

/** 사진에서 문구와 제품명을 읽는다. 서버는 사진을 저장하지 않는다. */
export async function readPhoto(image: Blob): Promise<PhotoReading> {
  const form = new FormData();
  form.append('photo', image, 'ad.jpg');
  const response = await send('photos', form);
  if (!response.ok) throw await failure(response);
  return (await response.json()) as PhotoReading;
}

export function createReview(body: {
  idempotency_key: string;
  product_query: string;
  company: string;
  ad_text: string;
}) {
  return post<Review>('reviews', body);
}

export function confirmProduct(reviewId: string, reportNo: string) {
  return post<Review>(`reviews/${reviewId}/product`, { report_no: reportNo });
}

export function saveDecision(
  claimId: number,
  body: { idempotency_key: string; verdict: Verdict; suggestion: string; note: string },
) {
  return post<Decision>(`claims/${claimId}/decisions`, body);
}

type RunEvent = { run: { id: number } } | { step: Step } | { error?: ApiError; review: Review };

/**
 * 검토를 돌린다. 서버가 단계를 끝낼 때마다 한 줄을 보내므로 화면의 진행 표시는 실제 단계다.
 * 도중에 연결이 끊기면 결과 줄이 오지 않는다. 그때도 실패로 알린다.
 */
export async function runReview(reviewId: string, method: Method, onStep: (step: Step) => void) {
  const response = await send(`reviews/${reviewId}/runs`, { method });
  if (!response.ok || !response.body) throw await failure(response);
  let last: { error?: ApiError; review: Review } | null = null;
  for await (const line of lines(response.body)) {
    const event = JSON.parse(line) as RunEvent;
    if ('step' in event) onStep(event.step);
    else if ('review' in event) last = event;
  }
  if (!last) throw new RequestFailed({ code: 'DISCONNECTED', message: '연결이 끊겼습니다. 다시 시도해 주세요.' }, 0);
  return last;
}

export async function* lines(body: ReadableStream<Uint8Array>): AsyncGenerator<string> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let rest = '';
  for (;;) {
    const { value, done } = await reader.read();
    rest += done ? decoder.decode() : decoder.decode(value, { stream: true });
    const parts = rest.split('\n');
    rest = parts.pop() ?? '';
    for (const part of parts) if (part.trim()) yield part;
    if (done) break;
  }
  if (rest.trim()) yield rest;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await send(path, body);
  if (!response.ok) throw await failure(response);
  return (await response.json()) as T;
}

async function send(path: string, body: unknown): Promise<Response> {
  const csrf = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1];
  const isForm = body instanceof FormData;
  try {
    return await fetch(`/api/v1/${path}`, {
      method: 'POST',
      headers: {
        ...(isForm ? {} : { 'content-type': 'application/json' }),
        ...(csrf ? { 'x-csrftoken': csrf } : {}),
      },
      body: isForm ? body : JSON.stringify(body),
    });
  } catch {
    throw new RequestFailed(
      { code: 'OFFLINE', message: '서버에 연결하지 못했습니다. 네트워크를 확인하고 다시 시도해 주세요.' },
      0,
    );
  }
}

async function failure(response: Response): Promise<RequestFailed> {
  const fallback = { code: 'UNKNOWN', message: '요청을 처리하지 못했습니다. 잠시 뒤 다시 시도해 주세요.' };
  const body = (await response.json().catch(() => null)) as { error?: ApiError } | null;
  return new RequestFailed(body?.error ?? fallback, response.status);
}

export function messageOf(error: unknown): string {
  return error instanceof RequestFailed ? error.message : '예상하지 못한 오류입니다. 다시 시도해 주세요.';
}

export async function getReview(reviewId: string): Promise<Review> {
  const response = await fetch(`/api/v1/reviews/${reviewId}`, { cache: 'no-store' });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as Review;
}
