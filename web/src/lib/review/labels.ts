import type { Issue, Step, Verdict } from './types';

export const VERDICT_LABEL: Record<Verdict, string> = {
  ALIGNED: '인정 범위 안',
  OVERREACH: '인정 범위보다 넓음',
  HOLD: '보류',
};

export const VERDICT_SHORT: Record<Verdict, string> = { ALIGNED: '범위 안', OVERREACH: '넓음', HOLD: '보류' };

export const ISSUE_LABEL: Record<Issue, string> = {
  DISEASE: '질병 치료로 읽힘',
  OUTCOME: '인정받지 않은 결과',
  CAUSALITY: '필요를 효과로 바꿈',
  CONDITION: '조건이 달라짐',
  NUMERIC: '근거 없는 수치',
  STRENGTH: '단정하는 표현',
};

/** 보류했을 때 담당자가 다음에 할 일. */
export const HOLD_NEXT: Record<string, string> = {
  NO_EVIDENCE: '신고 자료로는 참인지 알 수 없는 내용입니다. 시험 보고서나 인증서 같은 별도 자료로 확인해 주세요.',
  NOT_FUNCTIONAL: '몸에 대한 기능을 말하는 문구가 아닙니다. 인정 기능성과 비교할 내용이 없습니다.',
  CITATION_UNVERIFIED:
    '모델이 든 인용을 신고 원문에서 찾지 못했습니다. 판정을 확정하지 않았으니 원문을 직접 확인해 주세요.',
  CHECK_FAILED: '모델의 판정이 코드 검사와 어긋나 확정하지 않았습니다. 원문을 직접 확인해 주세요.',
};

export const STEP_LABEL: Record<Step['role'], { title: string; doing: string }> = {
  research: { title: '근거 검색어 만들기', doing: '광고 표현을 신고 자료의 말로 바꿉니다' },
  retrieve: { title: '근거 문단 찾기', doing: '이 제품의 신고 문서 안에서만 찾습니다' },
  judge: { title: '문구 판단', doing: '찾은 문단과 문구를 대조합니다' },
  verify: { title: '인용 검사', doing: '인용이 원문에 글자 그대로 있는지 확인합니다' },
};

export function dateText(iso: string | null | undefined): string {
  return iso ? iso.slice(0, 10).replaceAll('-', '.') : '기준일 없음';
}

const DATE_TIME = new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul',
  month: 'numeric',
  day: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

export function dateTimeText(iso: string): string {
  return DATE_TIME.format(new Date(iso));
}
