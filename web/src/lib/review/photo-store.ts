import type { AdPhotos } from './photo';

/**
 * 사진은 찍은 기기에만 둔다. 서버는 글자를 읽고 나면 사진을 버린다.
 * 다른 기기에서 같은 검수를 열면 사진 대신 글로 보인다.
 */
const STORE = 'photos';
// 이보다 오래된 검수의 사진은 지운다. 검수와 판정은 서버에 글로 남는다.
export const KEEP = 30;
// 방금 저장한 것은 화면이 바뀌자마자 바로 쓴다.
const recent = new Map<string, AdPhotos>();

type Kept = AdPhotos & { savedAt?: number };

function open(): Promise<IDBDatabase> {
  return new Promise((done, fail) => {
    const request = indexedDB.open('dietcheck', 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onsuccess = () => done(request.result);
    request.onerror = () => fail(request.error);
  });
}

async function withStore<T>(mode: IDBTransactionMode, work: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open();
  try {
    return await new Promise<T>((done, fail) => {
      const transaction = db.transaction(STORE, mode);
      const request = work(transaction.objectStore(STORE));
      // 요청이 성공해도 거래가 끝나기 전에는 저장된 것이 아니다.
      transaction.oncomplete = () => done(request.result);
      transaction.onerror = transaction.onabort = () => fail(transaction.error);
    });
  } finally {
    db.close();
  }
}

function dropOldest(store: IDBObjectStore) {
  const kept: [IDBValidKey, number][] = [];
  const walk = store.openCursor();
  walk.onsuccess = () => {
    const cursor = walk.result;
    if (cursor) {
      kept.push([cursor.key, (cursor.value as Kept).savedAt ?? 0]);
      cursor.continue();
      return;
    }
    kept.sort((a, b) => b[1] - a[1]);
    kept.slice(KEEP).forEach(([key]) => store.delete(key));
  };
}

export async function savePhotos(reviewId: string, photos: AdPhotos): Promise<void> {
  recent.clear();
  recent.set(reviewId, photos);
  // 저장 공간이 없거나 사생활 보호 모드면 이번 화면에서만 보인다. 검수는 글로 남으니 막지 않는다.
  await withStore('readwrite', (store) => {
    const put = store.put({ ...photos, savedAt: Date.now() } satisfies Kept, reviewId);
    dropOldest(store);
    return put;
  }).catch(() => undefined);
}

/** 이 기기에 남은 사진을 전부 지운다. 로그아웃하면 다음 사람에게 남지 않게 부른다. 지우지 못했으면 false. */
export async function clearPhotos(): Promise<boolean> {
  recent.clear();
  return withStore('readwrite', (store) => store.clear()).then(
    () => true,
    () => false,
  );
}

export function recentPhotos(reviewId: string): AdPhotos | null {
  return recent.get(reviewId) ?? null;
}

export async function loadPhotos(reviewId: string): Promise<AdPhotos | null> {
  return (
    recentPhotos(reviewId) ??
    (await withStore<AdPhotos | undefined>('readonly', (s) => s.get(reviewId)).catch(() => null)) ??
    null
  );
}
