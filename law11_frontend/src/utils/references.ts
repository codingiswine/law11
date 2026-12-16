import type { Reference } from "../types";

// 검색 결과에서 온 주소라 신뢰하지 않는다 — http(s)만 링크로 만든다.
function safeUrl(value: unknown): URL | null {
  try {
    const url = new URL(String(value));
    return url.protocol === "https:" || url.protocol === "http:" ? url : null;
  } catch {
    return null;
  }
}

interface SourcePayload {
  retrieved_cases?: { court_name?: string; case_number?: string }[];
  web_urls?: string[];
}
type LinkItem = { title?: string; link?: string };

/** 법령 외 도구의 source 페이로드(판례 retrieved_cases · 웹 web_urls · 뉴스/블로그 배열)를 화면용으로 맞춘다 (#109). */
export function parseReferences(payload?: SourcePayload | LinkItem[] | null): Reference[] {
  if (!payload) return [];
  if (!Array.isArray(payload) && payload.retrieved_cases) {
    return payload.retrieved_cases
      .filter((c) => c.case_number)
      .map((c) => ({ label: [c.court_name, c.case_number].filter(Boolean).join(" ") }));
  }
  const links: LinkItem[] = Array.isArray(payload) ? payload : (payload.web_urls ?? []).map((link) => ({ link }));
  return links.flatMap((item) => {
    const url = safeUrl(item.link);
    return url ? [{ label: item.title || url.hostname, url: url.href }] : [];
  });
}
