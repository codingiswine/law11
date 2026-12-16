# Law11 — 산업안전보건 법령 RAG 챗봇

**한국어** | [English summary](README.en.md)

[![CI](https://github.com/codingiswine/law11/actions/workflows/ci.yml/badge.svg)](https://github.com/codingiswine/law11/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB.svg)](https://reactjs.org/)
[![Qdrant](https://img.shields.io/badge/Qdrant-VectorDB-red.svg)](https://qdrant.tech/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Version](https://img.shields.io/badge/Version-1.22.2-orange.svg)]()

> **이 저장소가 보여주는 것**
> 1. 측정하고 고친 기록 — changelog 116건, 전부 실측 검증 포함
> 2. 검증 체계를 직접 만든 것 — 골든셋 30문항, 회귀 하니스, 장애 주입 5종, mutation test
> 3. 표준을 실측으로 기각한 것 — Cross-Encoder Reranking 제거 (Top-1 13.3% → 66.7%)

한국 산업안전보건·재난안전·중대재해 핵심 법령 9개(1,641개 조문 + 별표 93개)와 시설·소방 주변 법령 18개(#106)를 대상으로 한 **도메인 특화 RAG 시스템**입니다.  
PostgreSQL 정확 매칭 → Qdrant 의미 검색 → GPT-4o-mini 요약의 파이프라인으로 구성되며,  
멀티턴 세션, Citation 추적, SSE 기반 실시간 스트리밍을 지원하며, `/api/ask-multi` 전용 실험적 Self-RAG 할루시네이션 검증 경로도 별도로 제공합니다.

<div align="center">
  <img src="assets/law11_demo.webp" alt="Law11 Demo" width="800">
</div>

<table>
  <tr>
    <td><img src="assets/demo_shot1.png" alt="랜딩 화면" width="400"></td>
    <td><img src="assets/demo_shot2.png" alt="법령 답변 및 참고 법령 배지" width="400"></td>
  </tr>
  <tr>
    <td><img src="assets/demo_shot3.png" alt="LawSidePanel — DB 조문 원문" width="400"></td>
    <td><img src="assets/demo_shot4.png" alt="LawSidePanel — DB 미등록 법령의 법령정보원 링크" width="400"></td>
  </tr>
</table>

---

## 목차

- [프로젝트 개요](#프로젝트-개요)
- [시스템 아키텍처](#시스템-아키텍처)
- [RAG 파이프라인 상세](#rag-파이프라인-상세)
- [평가 파이프라인](#평가-파이프라인)
- [발견·수정 이력](#발견수정-이력)
- [클라우드 배포 경험 (AWS EC2)](#클라우드-배포-경험-aws-ec2)
- [트러블슈팅](#트러블슈팅)
- [운영 모니터링](#운영-모니터링)
- [기술 스택](#기술-스택)
- [빠른 시작](#빠른-시작)
- [데이터 현황](#데이터-현황)
- [API 레퍼런스](#api-레퍼런스)
- [개발 환경](#개발-환경)

---

## 프로젝트 개요

### 배경

작년 스타트업 인턴에서 만든 챗봇 프로젝트를 기반으로, 올해 호남권 최대 IT 교육기관 인턴십과 병행해 개인 프로젝트로 RAG 파이프라인을 전면 재설계(question_router 재작성, embedding_cache·self_rag_subgraph 신규 구현)했습니다. Self-RAG 할루시네이션 검증·Citation 추적·답변 품질 점수를 새로 추가했고, 이 과정에서 가지조문(제14조의2 등) 정규화 버그를 발견해 193개 조문을 복구했습니다. Cross-Encoder Reranking도 도입했으나 이후 실측에서 유해함이 확인돼 제거했습니다(#25). 평가 파이프라인에도 할루시네이션·Citation 검증을 확장 적용했습니다.

산업안전보건 실무자들은 9개 법령에 걸쳐 있는 수천 개 조문 중 관련 규정을 빠르게 찾아야 합니다. 기존 법제처 검색은 키워드 일치에 의존해 "안전관리자 선임 기준이 뭔가요?" 같은 자연어 질문에 답하기 어렵습니다.

Law11은 이 도메인에 특화된 RAG 시스템으로, **정확한 조문 번호를 모르는 상황**에서도 의미론적으로 가장 관련 있는 조문을 찾아 GPT가 실무 중심으로 해설합니다.

### 핵심 수치

**검증 · 품질 지표** — 전부 리포지토리의 eval 스크립트로 재현 가능한 실측값입니다 (교정된 골든셋 30케이스 기준, 측정 시점은 바로 아래):

> **측정 시점** — 아래 **검색 recall · RAGAS · 할루시네이션**은 2026-11-17 코퍼스(조문 1,641개 + 별표 93개, #104)로 재측정한 값입니다(#105). 그 전 측정은 2026-11-04 재동기화 코퍼스(조문 1,641개)였습니다(#71·#72). 재측정 전에 골든셋 정답 18/30이 낡아 있던 것을 먼저 교정했습니다(#69). 라우터 정확도 · pytest · 부하테스트 · 장애 주입은 조문 내용과 무관합니다.

| 지표 | 수치 | 조건 |
|---|---|---|
| 검색 Top-3 recall (벡터 단독) | **93.3%** · Top-1 73.3% · Top-5·10 100% | 골든셋 30케이스 ¹ — 직접 만든 문항이다. 외부 질의(고용노동부 법령해석, #102)로는 운영 경로 Top-3 **69.7%**(test 66건, #106에서 재측정) |
| RAGAS Faithfulness / Answer Relevancy / Context Precision / Context Recall | **0.740~0.773 / 0.606~0.614 / 0.994~0.996 / 0.935~0.964** | 30케이스(채점 28), 판정기 `gpt-4o-mini`(생성기와 분리 — #57), 같은 조건 3회 관측 범위. **Faithfulness의 실측 노이즈는 19.3%로 이전 추정(7~8%)의 2~3배다 — 이 지표의 단일 비교는 무의미하다(#72)** ² |
| 할루시네이션 | 조문 대조 후 GROUNDED **28/28** · **HALLUCINATION 0건** (판정기 원본 23/28, 3회 동일) | 판정기가 매회 지적한 5건 중 4건(GS-016·021·023·024)은 지적 문장이 제공 조문의 **복사**임을 기계 대조로 기각했고(#78), 1건(GS-002)은 별표 표의 칸 줄바꿈 때문에 기계 대조가 못 잡아 별표 5 원문과 손으로 대조해 기각했다(#105). 조작 답변 4종 음성 대조군은 3회 모두 4/4 HALLUCINATION으로 탐지된다. 골든셋 30 중 조문 근거 28건(웹 폴백 2건은 채점 대상 제외, #61), DB 수록 9개 법령 범위 내 ³ |
| 라우터 정확도 | **46/46 (100%)** | 키워드 fast-path + LLM 하이브리드, 판례 케이스 11개 포함 ⁴ |
| 멀티턴 회귀 eval | 시나리오 13개 | 전부 mutation test(fix 되돌리기)로 회귀 감지력 검증 |
| 자동화 테스트 / CI | pytest 286개 | GitHub Actions — 백엔드 pytest · 프론트 typecheck/build |
| 동시 접속 부하테스트 | 20명 동시 요청 무실패 | 설계 목표 10명의 2배 |
| 응답 시간 구간 분해 | 전체 p95 18.57초 중 **병목은 웹 폴백 경로(p95 20.02초)** | 20명×3라운드 60건, 경로별 분해 ⁶ |
| 장애 주입 테스트 | 결함 4건 발견·수정 | 의존성 5종(PG·Qdrant·OpenAI·Tavily·Naver) 개별 장애 주입 ⁵ |
| 문서화된 발견-수정 사이클 | changelog 109건 + 체계 도입 이전 7건 | 증상 → 근본 원인 → 실측 검증 형식, [CHANGELOG.md](CHANGELOG.md) |

¹ 복수 인정 조문 정책(#30)과 법령 용어 매핑(#33) 적용 후 값. **`eval_retrieval.py`는 Qdrant 벡터 검색만 측정하며 3단 계층을 타지 않는다** — 운영은 PG 정확매칭이 먼저다. 2026-11-04 신규 실패 GS-020(`제500조 내용은?`)은 운영 경로에서 `source: pg`로 정상 처리되므로 운영 기준 신규 실패는 0건이다(#71).
² 2026-10-19 실측(#57~#59). 그 전까지 평가 하니스는 운영과 **다른 프롬프트·온도**로 답변을 만들어 채점하고 있었다 — RAGAS 수치가 실제 서비스 품질을 대변하지 못했다는 뜻이다. #57에서 운영 프롬프트·온도로 통일하고 판정기를 생성기와 분리한 뒤, 같은 조건 3회씩 돌려 노이즈부터 측정했다. 괄호 안은 상대 범위(최대−최소 ÷ 평균).

| 조건 | Faithfulness | Answer Relevancy | Context Precision | Context Recall |
|---|---|---|---|---|
| 프롬프트 v1 (3회 평균) | 0.778 (2.50%) | 0.542 (0.80%) | 0.989 (1.48%) | 0.933 (0%) |
| 프롬프트 v3 (3회 평균, #58) | 0.801 (**8.45%**) | **0.576** (0.35%) | 0.989 (0.34%) | 0.933 (0%) |

#58의 프롬프트 개선으로 answer_relevancy가 노이즈의 7.6배 올랐고(0.5421 → 0.5755, 3회 모두 재현), 평균 답변 길이는 765자 → 386자로 줄었다. faithfulness는 평균이 올랐지만 v3 조건의 노이즈(8.45%)가 변화폭보다 커서 **개선을 주장하지 않는다** — 악화가 없었다는 것까지만 말할 수 있다. 노이즈가 조건에 따라 3.4배 달라지므로(2.50% ↔ 8.45%) 어떤 고정 임계값을 쓰든 faithfulness는 단일 실행 비교로 판단할 수 없다 (#59).

결과 파일: [`baseline_20261019_0423_full.json`](law11_backend/eval/results/baseline_20261019_0423_full.json) (3회 중 중앙값, 커밋됨) · 전체 이력 [baseline_history.md](law11_backend/eval/results/baseline_history.md). #40 **이전**(2026-07-19, RAGAS 한국어 인코딩 버그가 살아 있던 상태)의 0.86 / 0.79 / 0.71(#29)과, #40~#56 구간의 0.69~0.74는 측정 조건이 달라 위 분포에 합치지 않는다. answer_relevancy는 #39에서 지표 제외했다가 #40에서 복구됨.
³ 추적 중인 실행(`law11_backend/eval/results/hallucination_report.json`·`hallucination_repeat.json`, 원본 `baseline_20261117_1847_full.json`, 2026-11-17 측정)은 **판정기 원본** GROUNDED 23 · PARTIAL 1 · HALLUCINATION 4이고 3회 모두 같았다. 판정기 원본이 11-10의 26에서 23으로 내려간 것은 #104 이후 답변이 별표 표의 수치를 인용하면서 판정기가 표 형식 근거를 문장과 맞추지 못한 결과다 — 지적 5건 모두 대조 결과 근거에 있는 내용이었다(#105). 이하는 2026-11-10 측정 기록이다: 판정기 원본 GROUNDED 26 · PARTIAL 1 · HALLUCINATION 1, 3회 동일. 매회 걸린 2건(GS-004 `정기평가는 매년 1회 이상`, GS-016 `가스의 농도가 인화하한계 값의 25퍼센트 이상…`)은 지적 문장이 제공 조문에 **글자 그대로** 있는 것을 기계 대조로 확인해 기각했고, 그 결과가 조문 대조 후 27~28/28이다(회차에 따라 1건이 남는다 — #78). 3회 반복은 신호일 뿐 증거가 아니어서 결함 여부는 매번 조문 원문과 대조해 판단한다 — #71의 GS-024는 대조 결과 실제 결함이었고 #72에서 수정했다. 기계 대조는 **지적 문장의 숫자 전수 일치**와 **조문에 없는 부정 표현 부재**를 함께 요구한다(조문을 복사하고 수치만 바꾼 답변, 결론만 부정으로 뒤집은 답변을 기각하지 않기 위해 — `tests/test_judge_claim_evidence.py`). 탐지력은 조작 답변 4종(`eval/judge_negative_controls.json`)으로 확인하며 3회 모두 4/4 HALLUCINATION이다. **같은 입력·같은 프롬프트의 판정 결과는 날짜를 건너면 재현되지 않는다** — 2026-11-04에 27/28로 기록한 수치를 2026-11-10에 다시 돌리면 25/28이었다(#78). Citation 누락은 2026-11-17 실행에서 0/28이다(PostgreSQL 가동). 이전 기록: Citation 누락 0건은 2026-11-04 측정값이며, 2026-11-10 실행은 PostgreSQL 미가동으로 1건을 확인하지 못했다(`UNVERIFIED` — 통과가 아니다). **DB에 있는 9개 법령 범위 내 결과이며, 범위 밖 질문(웹 폴백 경로)까지 보증하지 않습니다.**
⁴ 판례 라우팅 케이스는 #38에서, "사고"가 든 법령 질문 3건은 #92에서 추가.
⁵ 상세는 #31.

⁶ 2026-10-14 실측(#56). 경로별 전체 p95 — PostgreSQL 11.30초 · Qdrant 14.76초 · **웹 폴백 20.02초**(60건 중 18건). 웹 폴백의 20초는 #31에서 연장한 타임아웃 상한이라 사실상 한계까지 대기한 값이며, 레이트리밋 방지용 `Semaphore(5)`가 동시 20명에서 대기열을 만든 영향이 겹친다. 웹 경로는 비스트리밍이라 생성 시간이 검색 구간에 흡수되므로 두 구간이 실제로 분리되는 건 메인 경로(PG·Qdrant)뿐이다. 상세는 [docs/eval.md](docs/eval.md).

**시스템 개요**:

| 항목 | 수치 |
|---|---|
| 수록 법령 | 핵심 9개 (조문 1,641개 + 별표 93개 — #104) + 주변 18개 (조문 1,043개 + 별표 86개 — #106) |
| 수록 판례 | 대법원 판례 52건 (6개 법령, 법령당 상한 100건) |
| 임베딩 모델 | `text-embedding-3-large` (3,072차원) |
| 평균 응답 시간 | < 3초 (스트리밍 첫 토큰 기준) |

---

## 시스템 아키텍처

<div align="center">
  <img src="assets/architecture.svg" alt="Law11 전체 아키텍처" width="900">
</div>

전체 구성은 위 다이어그램 참고. 메인 경로(`/api/ask`)만 요약하면:

```
질문 → question_router (키워드 fast-path → 애매하면 LLM 분류, DB 세션 컨텍스트 연동) → ToolPlan
     → tool_map: law_rag · case_law_rag · news · blog · websearch · db_query · general
     → law_rag_tool: ① PG 정확 매칭 → ② Qdrant 의미 검색 (top-10, threshold 0.45/0.5)
                      → ③ 스코프 경계 게이트(법령 질문이 아니면 여기서 중단, #79) → ④ 웹 폴백 (검색된 조문에 답이 없다고 모델이 인정한 경우도 여기로, #98)
     → GPT-4o-mini 스트리밍 (temperature 0.2) → SSE
        ├─ React 3패널 (사이드바 · 법령 칩 score 배지 · LawSidePanel 조문 원문)
        ├─ citations 테이블 (인용 조문 + 점수)
        └─ QA 로그 (JSONL)
```

> ⚠️ Self-RAG 검증(`self_rag_subgraph.py`: 할루시네이션 판정 → 관련성 판정 → 재검색 1회(검색 최대 2회) → 웹 폴백)은 `/api/ask-multi` 전용 실험 경로이며, 메인 `/api/ask`에는 적용되지 않습니다.

### 서비스 구성 (Docker Compose)

| 서비스 | 이미지 | 포트 | 역할 |
|---|---|---|---|
| `fastapi` | custom build | 8000 | FastAPI 백엔드 |
| `frontend` | Nginx Alpine | 3000 | React 정적 서빙 |
| `postgres` | postgres:15-alpine | 5432 | 조문 원문 + 대화 이력 + Citations |
| `qdrant` | qdrant/qdrant | 6333 | 벡터 유사도 검색 |

### 주요 파일 구조

| 파일 | 역할 |
|---|---|
| `core/plan.py` — `ToolPlan` | 라우터 출력: `tool` 이름 + `args` 딕셔너리 |
| `core/stream.py` — `ToolChunk` | 스트리밍 단위: `type` ∈ `{status,text,source,meta,error}` |
| `app/services/question_router.py` | LLM Hybrid 툴 선택 (키워드 fast-path + LLM fallback + DB 세션 컨텍스트) |
| `app/services/embedding_cache.py` | SQLite 기반 임베딩 캐시 (SHA-256 키) |
| `app/services/rag_grader.py` | 할루시네이션/관련성 판정 함수 (`/api/ask-multi` 전용, 실험적) |
| `app/services/self_rag_subgraph.py` | LangGraph Self-RAG 서브그래프 (4노드 + 2 conditional edge) — `/api/ask-multi` 전용, 실험적 |
| `app/services/langgraph_multi_agent.py` | LangGraph StateGraph 멀티 에이전트 (`/api/ask-multi` 전용, 실험적). 팩토리 함수(`_make_tool_node`)로 6개 tool 노드 생성(판례·뉴스·블로그·DB·웹·일반), 그래프는 모듈 로드 시 1회 컴파일 후 싱글턴 재사용 |
| `app/services/rag_service.py` | eval용 Qdrant 검색 래퍼 + `get_embedding_async` re-export |
| `app/services/law_scheduler.py` | APScheduler — 주간 법령·판례 업데이트 + 일일 chat_history 백업 (job 3개) |
| `app/services/backup_service.py` | `chat_history` JSON 덤프 (최근 30개 보관, #44) |
| `app/services/qa_logger.py` | Retrieval 메타데이터 JSONL 로깅 |
| `app/services/metrics_service.py` | Prometheus 메트릭 수집 |
| `app/api/routes.py` | SSE 엔드포인트, 세션 관리, Citation 저장, 품질 점수 |
| `app/config/settings.py` | 환경변수 로딩(python-dotenv) + 비동기 클라이언트 싱글턴 (OpenAI / Qdrant / SQLAlchemy) |
| `app/tools/law_rag_tool.py` | 3단 검색 + Citation 이벤트 + 웹 fallback 인용 추출 |
| `app/tools/law_updater_async.py` | 법제처 DRF API → PG + Qdrant 동기화 (비동기) |
| `app/tools/case_law_rag_tool.py` | 대법원 판례 RAG — `case_law_chunks` + Qdrant `case_laws` 컬렉션 (#38) |
| `app/tools/case_law_updater_async.py` | 법제처 DRF `target=prec` → 판례 수집·동기화 (#38) |

---

## RAG 파이프라인 상세

### 검색 계층 설계

단순 벡터 검색만으로는 "산업안전보건법 제17조"처럼 정확한 조문을 지정한 질문에서 노이즈가 생깁니다. 반대로 PostgreSQL 정확 매칭만 쓰면 "안전관리자 선임 기준은?" 같은 개념형 질문에서 조문 번호를 알 수 없어 검색이 실패합니다. 두 방식을 계층화해 각 쿼리 유형에 최적의 경로를 사용합니다.

```
질문 유형          경로                                  특징
────────────────────────────────────────────────────────────────
직접 조문 조회   PostgreSQL 정확 매칭 (1ms)              법령명 + 조문번호 인덱스
개념형 질문      Qdrant top-10 → 코사인 상위 5           코사인 유사도 순
외국/국제 법령   Web Search 즉시 분기                    OSHA, ISO 등 키워드 감지
법령 외 질문     Web Search Fallback                     일반 웹 검색
```

### Reranking을 쓰지 않는 이유

초기에는 Qdrant 후보 10개를 `cross-encoder/ms-marco-MiniLM-L-6-v2`로 재순위했지만, 교정된 골든셋 30케이스 실측(`eval/_rerank_experiment.py`)에서 이 영어 전용 모델이 한국어 조문을 사실상 무작위 재배열해 **Top-1 정확도를 66.7% → 13.3%로 파괴**하는 것이 확인돼 제거했습니다. 다국어 CE(`mmarco-mMiniLMv2`)도 순수 벡터 순서를 이기지 못했습니다 (`text-embedding-3-large`가 이미 충분히 강력). 상세는 changelog #25 참고.

### 임베딩 캐시

동일한 질문의 반복 임베딩 생성을 방지하기 위해 SQLite 기반 로컬 캐시를 구현했습니다 (`embedding_cache.py`). 캐시 히트 시 OpenAI API 호출 없이 즉시 반환합니다.

```python
# 캐시 키: SHA-256(query text)
# 저장: .cache/embedding_cache.db (SQLite)
```

### Self-RAG 할루시네이션 검증

> ⚠️ **실험적 기능** — `/api/ask-multi`(LangGraph 멀티 에이전트) 전용이며, 메인 `/api/ask` 경로(law_rag_tool.py)에는 적용되지 않습니다.

`/api/ask-multi` 경로의 답변은 `self_rag_subgraph.py`의 LangGraph 서브그래프를 거쳐 품질을 검증합니다.

```
retrieve() → grade_hallucination() → grade_relevance()
                  ↓ HALLUCINATION           ↓ NOT_RELEVANT
              재검색 1회 (검색 최대 2회)   websearch_fallback()
```

- **GROUNDED**: 답변의 모든 주장이 조문에서 확인 가능 → 그대로 반환
- **PARTIAL**: GROUNDED와 같이 관련성 판정으로 진행
- **HALLUCINATION**: 재검색 1회, 그래도 HALLUCINATION이면 웹 검색 fallback
- **NOT_RELEVANT**: 검색 결과가 질문과 무관 → 웹 검색 fallback

### 멀티턴 세션

프론트엔드가 `session_id`(UUID)를 생성해 매 요청에 포함합니다. 백엔드는 `chat_history` 테이블에서 최근 5개 교환 쌍을 읽어 LLM 프롬프트 앞에 삽입합니다.

```python
# app/services/question_router.py
async def _load_session_context(session_id: str, limit: int = 5) -> str:
    """DB에서 최근 N 교환 쌍을 '사용자: ...\nLaw11: ...' 형식으로 반환"""
```

### Citation 추적

법령 RAG 경로에서 GPT에 전달한 조문의 메타데이터(law_name, article_number, score, rank)를 `citations` 테이블에 저장하고 SSE `source` 이벤트로 클라이언트에 전송합니다. 프론트엔드는 신뢰도 점수 배지가 있는 법령 칩으로 표시합니다.

### 답변 품질 점수

응답이 DB에 저장될 때 자동으로 품질 점수를 산출합니다. 법령명 참조(`「...」`)와 조문 번호(`제N조`) 출현 횟수를 기반으로 35–100점을 계산하며(기본 35점), `chat_history.score` 컬럼에 저장됩니다.

---

## 평가 파이프라인

RAGAS 기반 오프라인 평가 + 라우터·검색·할루시네이션·멀티턴 회귀 eval. 평가 구조, 실행 명령, 베이스라인 이력, 부하 테스트 상세: [docs/eval.md](docs/eval.md)

- **골든셋 30케이스** (`eval/golden_dataset.json`, 13건 오염 교정 후 — #25): 개념형 13 · 기준/설치 10 · 직접 조문 4 · 처벌 3
- **메트릭**: RAGAS 4종 — Faithfulness · Answer Relevancy · Context Precision · Context Recall (판정기 `JUDGE_MODEL`=`gpt-4o-mini`, 생성기 `LLM_MODEL`과 분리 — #57, ragas 0.1.21) + 검색 Top-k · 라우터 정확도 · 할루시네이션/Citation · 멀티턴 시나리오 13개(mutation test 검증)
- **회귀 판정** (`python -m eval.harness --compare`): 직전 baseline 대비 **지표별** 판정선 이상 하락 시 exit 1 — answer relevancy 3.2% · context recall 6.1% · context precision 2.0%. 판정선은 상수가 아니라 같은 조건 3회 실측 노이즈의 2배로 **파생**되며(하한 2%), 노이즈 상수를 갱신하면 함께 따라온다. faithfulness는 노이즈가 19.3%(2026-11-04 실측)라 2배가 38.7%가 되어 탐지력이 없으므로 **단일 실행 판정에서 제외**하고 `--repeat`으로만 본다. 판정선이 노이즈 아래로 내려가면 pytest가 막는다 (`eval/gates.py`, `tests/test_eval_gates.py`, 산출 근거 #74)
- **노이즈 먼저 측정** (`--repeat N`): 같은 설정을 N회 돌려 평균·최소·최대·상대범위를 출력한다. 조건이 바뀌면 노이즈도 바뀌므로(v1 2.50% ↔ v3 8.45%) 변경 전후를 비교하기 전에 먼저 실행한다 (#59). `baseline_*.json`의 `per_case_results`에는 케이스별 RAGAS 점수가 함께 남아, 집계가 흔들렸을 때 어느 케이스가 움직였는지 추적할 수 있다 (#77)
- **판정기 흔들림 확인** (`python -m eval.eval_hallucination --repeat N`): 같은 입력을 N회 판정해 **케이스별 이력**을 낸다 — 매회 지적되는 케이스(조문 대조 대상)와 회차마다 뒤집히는 케이스(판정기 불안정)를 구분한다. 반복성은 신호이지 증거가 아니다. #72에서 GS-024는 3/3 반복된 실제 결함이었고, GS-004는 3/3 반복된 오탐이었다 (#77)
- **항목별 rubric 채점** (`python -m eval.eval_rubric`, #80): 질문 유형별(처벌·직접 조문·기준/설치·개념형) rubric을 정의하고 항목마다 **독립 판정**한다(structured output). 산출물은 평균이 아니라 **어느 항목이 깎였는지**다 — RAGAS 점수 하나와 할루시네이션 판정 한 축은 "무엇이 부족한지"를 말해주지 못한다. 실제로 #72의 결함(처벌 분기 조건 소실)은 사람이 답변을 읽어서 찾았다. 조문이 규정하지 않는 항목은 `해당없음`으로 빼며 0점으로 세지 않는다
- **지적 문장 기계 대조** (#78): 판정기가 지적한 문장이 제공 조문의 복사인지 코드로 대조해(`claim_evidence`) 오탐을 기각하고, 판정기 원본 수치와 **나란히** 출력한다. 판정기가 반복해서 틀리는 일은 하나 — 긴 조문 안에서 어구를 찾는 것이다. 기각 조건은 길이·일치율에 더해 **숫자 전수 일치**와 **조문에 없는 부정 표현 부재**를 요구한다(조문을 복사하고 수치만 바꾼 답변을 기각하지 않기 위해). 탐지력은 조작 답변 4종(`eval/judge_negative_controls.json` — `--result`로 돌린다)으로 확인한다

대표 수치 (검색 · RAGAS · 할루시네이션은 2026-11-17 코퍼스 재측정 — #105, 나머지는 2026-09-19 재검증):

| 지표 | 값 |
|---|---|
| 검색 Top-3 recall (벡터 단독) | 93.3% (Top-1 73.3%, Top-5·10 100%) — 재동기화 전 96.7% (Top-1 76.7%) |
| RAGAS F / AR / CP / CR | 0.740~0.773 / 0.606~0.614 / 0.994~0.996 / 0.935~0.964 — 같은 조건 3회 범위 (#105) |
| 할루시네이션 | 조문 대조 후 GROUNDED 28/28 · HALLUCINATION 0 — 판정기 원본 23/28, 3회 동일 (`hallucination_report.json`, #78·#105; 1건은 별표 원문 수동 대조) |
| 라우터 정확도 | 46/46 (키워드·LLM 동일, #92에서 3건 추가) |
| 멀티턴 회귀 | 시나리오 13개 |
| 부하 (2026-07-15) | 20명 동시 무실패, Total p50 11.2s |

2026-09-19 재검증: pytest 68 · 라우터 43/43 · Top-3 recall 96.7% · 할루시네이션 0/30 · 멀티턴 5/5 · RAGAS 회귀 없음 — 전 항목 일치. (이후 #51에서 버전 동기화 2개, #56에서 구간 계측 2개, #60에서 changelog 건수 대조 1개, #61에서 검색 계층 판단 11개가 추가되어 84개, 이후 #63~#72에서 11개가 더 추가되어 95개, #74에서 판정선 가드 24개가 더 추가되어 119개, #75에서 영문 README 서술 대조 1개가 더 추가되어 120개, #76에서 CHANGELOG 기준 버전 대조 1개, #77에서 반복 판정 집계 3개, #78에서 지적 문장 기계 대조 9개·Citation 검증 4개·대조군 리포트 분리 1개, #79에서 스코프 경계 게이트 47개, #80에서 rubric 집계 규칙 13개, #81에서 세션 목록 범위 3개, #82에서 인용 출처 1개, #83에서 오류 청크 비노출 2개, #84에서 news/blog 울타리 4개, #85에서 turn_index 짝 1개, #86에서 갱신 단일 실행 2개, #87에서 루프 비차단 2개, #88에서 단일 클라이언트 규칙 2개, #89에서 실험 경로 배선 4개, #90에서 운영 위생 5개, #91에서 대시보드 XSS 1개, #92에서 라우터 뉴스 키워드 6개, #93에서 정의 조문 매핑·결론 규칙 2개, #94에서 웹 폴백 범위 표시 2개, #95에서 우선 법령 목록·위임 규칙 2개, #96에서 후속 질문 검색어 4개, #97에서 시행 예정 표시 3개, #98에서 미확인 웹 폴백 4개, #99에서 벌칙 조문 조회 5개, #100에서 용어 매핑 1개, #101에서 우선 법령 그룹 1개, #102에서 법령 계열 검색 1개, #103에서 법령 표기 파싱 5개, #104에서 별표 8개, #106에서 주변 법령·임베딩 한도 5개, #107에서 적용 대상 확인 3개, #108에서 판례 필터·웹 폴백 근거 4개, #109에서 메트릭·별표 문구 5개가 더 추가되어 현재 286개)

```bash
# RAGAS(ragas 0.1.21)는 앱이 고정한 langchain 0.3.x와 충돌하므로 전용 venv에서 돈다 (#69, #90)
cd law11_backend
python -m venv .venv-eval && source .venv-eval/bin/activate
pip install -r requirements.txt && pip install -r requirements-eval.txt   # 두 번에 나눠야 뒤 핀이 langchain 계열을 내린다(한 번에 주면 pip가 충돌로 실패)
python -m eval.harness --compare                           # RAGAS 회귀
python -m eval.eval_retrieval                              # 검색 (무료, 앱 venv에서도 됨)
```

---

## 발견·수정 이력

증상 → 근본 원인 → 실측 검증 형식으로 116건을 기록했습니다.
전체 목록: [CHANGELOG.md](CHANGELOG.md)

대표 사례:
- 골든 데이터셋 13건 오염 발견 — 교정하자 Top-3 recall이 46.7% → 40.0%로 오히려 하락, 가짜 성공이 걷힌 결과 (#25)
- 가지조문(제N조의M) 정규화 붕괴로 소실돼 있던 조문 193개 복구 (#28)
- 표준처럼 쓰던 Cross-Encoder Reranking이 유해함을 실측 후 제거 (#25)

---

## 클라우드 배포 경험 (AWS EC2)

로컬 Docker Compose 환경을 AWS EC2(t3.micro, Amazon Linux 2023)에 실제로
배포해본 경험입니다. 단순히 서버를 켜는 것을 넘어, 배포 과정에서 마주친
두 가지 실제 문제를 직접 진단하고 해결했습니다.

### 배포 전 보안 점검

Claude Code로 배포 전 체크리스트를 점검하여, PostgreSQL(5432)과
Qdrant(6333/6334)가 기본 설정상 `0.0.0.0`에 바인딩되어 외부에 노출될
수 있는 문제를 발견했습니다. FastAPI/React는 실제 사용자 접속이
필요하므로 `0.0.0.0`으로 유지하되, DB/Qdrant는 컨테이너 내부 통신만
필요하므로 `127.0.0.1`로 바인딩을 제한하여, AWS 보안그룹 설정을
깜빡하더라도 DB가 원천적으로 외부에 노출되지 않도록 조치했습니다.

### 세션 목록 범위 — 로컬에서 재현되지 않던 유출 (#81)

`/api/history`가 `user_id`로 거르는데 그 값이 모든 요청에 같은 상수라,
사이드바가 **전체 방문자의 대화 목록(본문 포함)** 을 받아 그리고 있었습니다.
1인 개발에서는 브라우저가 하나라 "남의 대화"가 보일 일이 없어 드러나지
않는 결함이었습니다. 신원 모델이 없으므로 브라우저가 가진 세션 ID
(`randomUUID`)만 "내 것"의 근거로 삼아, 목록은 그 ID들로만 조회하도록
바꿨습니다 — 목록 API가 ID를 흘리지 않는 것이 UUID 기반 접근의 전제입니다.

### 보안 점검 — 프레임워크 밖의 한 페이지 (#91)

외부 텍스트가 모델·브라우저에 닿는 지점을 전수 추적하고 의존성 취약점을
`pip-audit`·`npm audit`으로 실측했습니다. 프론트는 React + `react-markdown`이라
안전했지만, 백엔드가 손으로 쓴 `/api/dashboard` HTML 한 장이 대화 본문을
`innerHTML`에 그대로 넣어 **저장형 XSS**였습니다 — 질문창에 심은 스크립트가
대시보드를 여는 운영자 브라우저에서 실행되는 구조. 본문 목록을 제거하고 남은
필드는 이스케이프하며, nginx에 CSP(`script-src 'self'`) 등 보안 헤더를 추가했습니다.
npm 취약점은 19 → 9(high·critical 0, 남은 건 빌드 도구), pip 20건은 fastapi·langchain
메이저 상향이 필요해 수치와 해소 버전을 기록해 두었습니다.

### 트러블슈팅 1 — Docker Buildx 누락

`docker compose up -d` 실행 시 `compose build requires buildx 0.17.0
or later` 에러 발생. Docker 엔진은 설치됐지만 이미지 빌드에 필요한
buildx 플러그인이 없었던 것이 원인이었습니다. GitHub Releases API로
최신 버전을 동적으로 조회해 `~/.docker/cli-plugins/`에 직접 설치하여
해결했습니다. (첫 시도에서는 하드코딩한 버전 태그가 존재하지 않아
9바이트짜리 에러 페이지만 다운로드되는 문제를 겪었고, 파일 크기로
다운로드 실패를 판별한 뒤 동적 버전 조회 방식으로 재해결했습니다.)

### 트러블슈팅 2 — crypto.randomUUID Secure Context 에러

배포 후 프론트엔드 접속 시 흰 화면과 함께
`crypto.randomUUID is not a function` 에러 발생. 브라우저 Console
로그를 통해 원인을 특정했습니다 — `crypto.randomUUID`는 브라우저
보안 정책상 HTTPS 또는 localhost에서만 동작하며, IP 주소를 통한
평문 HTTP 접속은 "안전하지 않은 컨텍스트"로 간주되어 API 자체가
차단됩니다. 도메인·인증서 없이도 빠르게 검증하기 위해 SSH 로컬
포트 포워딩(`ssh -L 3000:localhost:3000`)으로 원격 포트를
localhost로 위장시켜 문제를 우회했습니다.

### 배포 스택

- **인프라**: AWS EC2 (t3.micro, Amazon Linux 2023), 보안그룹으로
  인바운드 포트 제한
- **접근 제어**: IAM 사용자 분리, MFA, Budget 알림으로 계정 보안 확보
- **비밀 정보 관리**: `.env` 파일은 git에 포함하지 않고 `scp`로 직접
  전송, Claude Code로 git 히스토리 내 유출 여부 사전 검증

---

## 트러블슈팅

| 증상 | 원인 | 해결 |
|---|---|---|
| 벡터 검색 결과 없음 | Qdrant 데이터 미적재 | `law_updater_async --all` 실행 |
| `DB_PASS` 오류로 시작 실패 | `.env` 파일 누락 | `.env.example` 복사 후 값 입력 |
| SSE 응답 끊김 | Nginx 프록시 버퍼링 | `proxy_buffering off` 설정 확인 |
| 임베딩 캐시 오류 | `.cache/` 권한 문제 | `chmod 777 .cache/` |
| uvicorn 명령어 없음 | pyenv venv 충돌 | `python -m uvicorn` 사용 |

---

## 운영 모니터링

job 시간표, QA 로그 필드, 메트릭 전체 목록, 수동 트리거 명령: [docs/ops.md](docs/ops.md)

- **스케줄러** (`law_scheduler.py`, APScheduler, KST): `weekly_law_update` 월 03:00 법령 동기화 · `weekly_case_law_update` 월 04:00 판례 동기화 · `daily_chat_backup` 매일 05:00 `chat_history` 백업 (최근 30개 보관)
- **Prometheus 메트릭** (`GET /api/metrics`): 요청 수 · 응답 시간 · 토큰 · 에러 · agent 사용량 · 처리 중 요청, 6종
- **QA 로그**: 요청마다 retrieval 메타데이터(tool, selected_source, confidence_score 등)를 `eval/logs/qa_YYYYMMDD.jsonl`에 기록 — `perf_report.py` 입력
- **대시보드**: `GET /api/dashboard` (HTML)

---

## 기술 스택

### Backend

| 기술 | 버전 | 용도 |
|---|---|---|
| FastAPI | 0.115 | 비동기 API 서버, SSE 스트리밍 |
| SQLAlchemy | 2.0 | 비동기 PostgreSQL ORM |
| asyncpg | 0.30 | PostgreSQL 비동기 드라이버 |
| Qdrant Client | 1.11 | 벡터 유사도 검색 |
| LangGraph | 0.2 | Self-RAG 서브그래프 + 멀티 에이전트 |
| LangChain | 0.3 | LLM 체인 유틸 |
| APScheduler | 3.x | 법령 자동 업데이트 스케줄러 |
| RAGAS | 0.1 | RAG 평가 파이프라인 |
| Prometheus Client | - | 운영 메트릭 수집 |

### Frontend

| 기술 | 버전 | 용도 |
|---|---|---|
| React | 19 | UI 컴포넌트 (3패널 레이아웃) |
| TypeScript | 5.9 | 타입 안전성 |
| Vite | 7.1 | 빌드 도구 |
| TailwindCSS | 4.1 | 스타일링 |

**UI 구조:** 좌측 다크 사이드바(대화 히스토리) + 중앙 채팅 + 우측 법령 패널(클릭 시 조문 원문 표시, DB 미등록 법령은 법령정보원 링크)

### Infrastructure

```
Docker Compose  │  Nginx Alpine (프론트엔드 서빙)
PostgreSQL 15   │  Qdrant (벡터 DB)
SQLite          │  임베딩 캐시 (.cache/embedding_cache.db)
```

---

## 빠른 시작

사전 요구사항: Docker 20.10+ / Compose 2.0+, OpenAI API 키

```bash
git clone https://github.com/codingiswine/law11.git
cd law11

# 환경 변수 설정
cp law11_backend/.env.example law11_backend/.env
# law11_backend/.env 편집: OPENAI_API_KEY, DB_PASS 입력

# 빌드 및 실행
docker compose up --build

# 법령 데이터 로드 (최초 1회, 별도 터미널)
docker compose exec fastapi python -m app.tools.law_updater_async --all
```

| 서비스 | URL |
|---|---|
| 프론트엔드 | http://localhost:3000 |
| API 문서 (Swagger) | http://localhost:8000/docs |
| 헬스 체크 | http://localhost:8000/health |

### 환경 변수

필수 3개: `OPENAI_API_KEY` · `DB_PASS` · `LAW_OC_ID`(법제처 DRF OC ID). 선택 변수(`ADMIN_API_KEY`, `LLM_MODEL`, `EMBEDDING_MODEL`, `QDRANT_*`, `CORS_ORIGINS`, `TAVILY_API_KEY`, `NAVER_*`) 전체 표: [CONTRIBUTING.md](CONTRIBUTING.md#환경-변수)

---

## 데이터 현황

### 수록 법령

| 법령명 | 조문 수 |
|---|---|
| 산업안전보건기준에 관한 규칙 | 672 |
| 산업안전보건법 시행규칙 | 252 |
| 산업안전보건법 | 188 |
| 산업안전보건법 시행령 | 125 |
| 재난 및 안전관리 기본법 시행령 | 187 |
| 재난 및 안전관리 기본법 | 147 |
| 재난 및 안전관리 기본법 시행규칙 | 41 |
| 중대재해 처벌 등에 관한 법률 | 16 |
| 중대재해 처벌 등에 관한 법률 시행령 | 13 |
| **합계** | **1,641** (2026-11-03 법제처 DRF 재동기화 기준 — 2026-10-27 산업안전보건법 개정 반영, #63) |

위 9개가 **핵심 범위**입니다 — 서울시 자치구 재난안전관리팀이 메인으로 보는 법령으로 지정한 범위입니다. 여기에 별표 93개(#104)와, 실무자 질문(수영장·계단 안전성 평가, 소화기, 소방기본법)이 범위 밖으로 새는 것을 보고 근거를 원문으로 확인해 넣은 **주변 법령 18개**(#106: 체육시설법·시설물안전법·건축물관리법·소방시설법·소방기본법 각 법·시행령·시행규칙, 건축법·시행령·피난·방화구조 규칙 — 조문 1,043개 + 별표 86개)가 더해집니다. 판례는 핵심 9개만 수집합니다.

⚠️ 산업안전보건법은 법제처 API가 **최신 공포본(2027-04-28 시행 예정판)**을 주므로 188개 조문의 시행일자가 미래이고, 그중 18개는 본문도 시행 전 개정 내용이다. 답변에 시행 예정 경고가 붙는다 (#97).

### 법령 자동 업데이트

법제처 DRF(Data Release Format) API를 통해 법령 개정 시 자동으로 PostgreSQL과 Qdrant를 동기화합니다. `law_scheduler.py`가 FastAPI lifespan에 등록되어 **매주 월요일 새벽 3시**에 자동 실행됩니다.

---

## API 레퍼런스

전체 요청/응답 형식과 curl 예시: [docs/api.md](docs/api.md)

| 엔드포인트 | 설명 |
|---|---|
| `POST /api/ask` | 법령 질의 — SSE 스트리밍 (`status` / `text` / `source` / `saved` / `error`) |
| `POST /api/ask-multi` | LangGraph 멀티 에이전트 + Self-RAG (실험적, SSE) |
| `GET` · `DELETE /api/session/{id}` | 세션 대화 이력 조회 · 삭제 |
| `GET /api/law?name=&article=` | 특정 조문 직접 조회 |
| `GET /api/history` · `/api/history/stats` | 전체 대화 이력 · 통계 |
| `POST /api/feedback` | 👍/👎 피드백 |
| `GET /api/metrics` · `/api/metrics/summary` | Prometheus 메트릭 · 요약 |
| `GET /api/dashboard` | 운영 대시보드 (HTML) |
| `POST /api/admin/update-laws` · `/api/admin/backup-chat-history` | 관리자 — `X-Admin-Key` 필요, 키 미설정 시 503 |
| `GET /health` | 헬스 체크 (`settings.APP_VERSION` 반환) |

---

## 개발 환경

로컬 실행(백엔드·프론트), 테스트, Docker 명령어: [CONTRIBUTING.md](CONTRIBUTING.md)

---

## 라이선스

MIT License © 2024 Daniel Shin

---

<div align="center">
  <p>Developer: Daniel Shin · <a href="mailto:codingiswine@gmail.com">codingiswine@gmail.com</a> · <a href="https://github.com/codingiswine">@codingiswine</a> (GitHub)</p>
</div>
