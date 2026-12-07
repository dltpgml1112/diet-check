import 'server-only';
import { cookies } from 'next/headers';

/** Django 주소. 브라우저는 이 주소를 모르고 `next.config.ts` 의 rewrite 를 거친다. */
export const API_URL = process.env.API_URL ?? 'http://127.0.0.1:8000';

export class ApiUnavailable extends Error {}

/** 서버 컴포넌트에서 읽는다. 방문자의 쿠키를 그대로 넘겨 그 사람의 검수만 본다. */
export async function read<T>(path: string): Promise<T | null> {
  const cookie = (await cookies()).toString();
  let response: Response;
  try {
    response = await fetch(`${API_URL}/api/v1/${path}`, { headers: { cookie }, cache: 'no-store' });
  } catch (error) {
    throw new ApiUnavailable('검수 서버에 연결하지 못했습니다.', { cause: error });
  }
  if (response.status === 404 || response.status === 401) return null;
  if (!response.ok) throw new ApiUnavailable(`검수 서버가 ${response.status} 로 답했습니다.`);
  return (await response.json()) as T;
}
