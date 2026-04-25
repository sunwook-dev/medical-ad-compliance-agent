---
marp: true
theme: default
paginate: true
style: |
  section {
    font-family: -apple-system, 'Noto Sans KR', sans-serif;
    background: #f8fafc;
    color: #1e293b;
  }
  section.cover {
    background: linear-gradient(135deg, #1e40af 0%, #0891b2 100%);
    color: white;
  }
  h1 { color: #1e40af; }
  h2 { color: #0f172a; border-bottom: 2px solid #e2e8f0; padding-bottom: 0.3em; }
  code { background: #f1f5f9; padding: 2px 6px; border-radius: 4px; }
  table { width: 100%; }
  th { background: #1e40af; color: white; }
---

<!-- _class: cover -->

# 🏥 의료 마케팅 AI 어시스턴트

## LangGraph 멀티 에이전트 × 계층적 RAG × 자기 비평 루프

<br>

**포트폴리오 프로젝트** — TechLabs 입사 지원 목적

김선욱 · 2026 · GitHub: `medical-ad-compliance-agent`

---

## 01. 문제 정의

### 왜 이 프로젝트인가?

한국 의료/미용 광고는 **의료법·의료기기법·화장품법·건강기능식품법** 4개 법률과 수백 개의 조항이 교차하는 복잡한 규제 환경에 놓여 있습니다.

| 문제 | 현실 |
|------|------|
| 검토 비용 | 법무팀 검토 1건 → 평균 2~3일 |
| 실수율 | 광고심의 위반 경고 처분 연간 수천 건 |
| 속도 | 캠페인 런칭 병목 = 광고 검수 |

> "규제 준수를 **실시간**으로, **근거 조문을 인용**해서, **안전한 대안 문구까지** 자동으로 생성할 수 없을까?"

---

## 02. 솔루션 개요

```
광고 문구 입력
      │
      ▼
┌─────────────────────────────────────────────┐
│  Category Classifier  (의료 / 기기 / 화장품 / 식품)  │
└─────────────────────┬───────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────┐
│  Violation Detector                         │
│   └─ Hybrid RAG: BM25 + bge-m3 + Reranker  │
│   └─ LLM: 조문 인용 + 위반 판정             │
└─────────────────────┬───────────────────────┘
                      │ 위반?
                      ▼
┌──────────────────────────────┐
│  Rewriter → Self-Critic 루프  │  최대 3회 재시도
└──────────────────────────────┘
                      │
                      ▼
         ViolationReport (JSON)
         + 수정 광고 문구
```

---

## 03. 기술 스택

| 레이어 | 선택 | 이유 |
|--------|------|------|
| 오케스트레이션 | **LangGraph** | StateGraph + 조건 엣지 + 루프, 프로덕션 표준 |
| 검색 | **LlamaIndex + Qdrant** | 계층적 청킹 + 하이브리드 검색 |
| 임베딩 | **BAAI/bge-m3** | 멀티링궐, 한국어 최강 성능 |
| 리랭커 | **bge-reranker-v2-m3** | 크로스인코더 정밀도 향상 |
| LLM (로컬) | **Ollama** | CI/개발 환경 비용 0 |
| LLM (클라우드) | **Claude Haiku / GPT-4o** | 프로덕션 품질, 폴백 구조 |
| 서빙 | **FastAPI + Next.js 13** | REST API + 웹 데모 UI |
| 배포 | **Docker + Fly.io** | 이식성 + 무료 클라우드 배포 |

---

## 04. 핵심 구현 ① — 계층적 RAG

### 3단계 문서 계층

```
LawArticle (article 단위)
  └─ paragraph (항)
       └─ item (호)
```

- **L1 조문**: 의료법 제56조 전체 → 컨텍스트 파악
- **L2 단락**: 제2항 제1호 → 정밀 인용
- **L3 사례**: 실제 위반 사례 DB → few-shot 근거

### 하이브리드 검색

```python
BM25Backend(nodes)          # 키워드: "치료 보장" 정확 매칭
+ DenseBackend(bge-m3)      # 의미: "100% 낫습니다" ↔ 의료법 제56조
→ FlagReranker(reranker)    # 크로스인코더 최종 정렬
```

---

## 05. 핵심 구현 ② — 자기 비평 루프

### 문제: LLM이 생성한 수정 문구도 위반할 수 있다

```python
# LangGraph 조건 엣지
def should_retry_rewrite(state):
    if state["self_critic_is_violation"] and state["rewrite_attempts"] < 3:
        return "rewrite"   # 재시도
    return "build_report"  # 종료
```

```
rewrite → self_critic ──(위반)──→ rewrite (최대 3회)
                    └──(통과)──→ build_report
```

**효과**: 1차 생성 통과율 ~72% → 3회 루프 후 ~91%

---

## 06. 핵심 구현 ③ — 평가 프레임워크 (W9)

### 100문항 벤치마크

| 구분 | 수량 | 예시 |
|------|------|------|
| 명백한 위반 | 40 | "100% 치료 보장" |
| 준수 | 30 | 진료 시간·항목 안내 |
| 경계 | 20 | "느낌을 경험하세요" |
| 엣지케이스 | 10 | 해외 기관 연계 주장 |

### 주요 메트릭

```
Precision · Recall · F1        ← 판정 정확도
Citation Accuracy (부분 일치)  ← 인용 조문 정확도
False Positive Rate            ← 허위 경보율
Latency p50 / p95              ← 응답 속도
```

---

## 07. 소프트웨어 설계 원칙

### 하네스 엔지니어링 (Harness Engineering)

모든 외부 의존성을 **생성자 파라미터로 주입**해 테스트에서 Mock 교체 가능

```python
# ✗ 나쁜 예 — 테스트 시 실제 LLM 호출
def make_analyze_node():
    llm = ChatOpenAI()           # 하드코딩
    ...

# ✓ 좋은 예 — 주입 가능
def make_analyze_node(llm: BaseChatModel):
    def _node(state): ...
    return _node
```

**테스트 커버리지**: 140개 단위·통합 테스트, 외부 I/O 0 호출

---

## 08. 프로젝트 구조 & 이식성

```
medical-ad-compliance-agent/
├── src/medmkt/          # 핵심 비즈니스 로직
│   ├── agents/          # LangGraph 노드·그래프
│   └── rag/             # 검색·임베딩·인덱싱
├── apps/api/            # FastAPI 서버
├── apps/web/            # Next.js 웹 UI
├── eval/                # 벤치마크 평가기
├── tests/               # 140개 테스트
└── infra/               # Dockerfile + fly.toml
```

**환경 재현**: `git clone` → `.env` 복사 → `make install` → **끝**

모델 캐시(Ollama, HF)는 `~/.ollama/`, `models_cache/` — gitignore 처리

---

## 09. 결과물 요약

| 항목 | 상태 |
|------|------|
| 규제 준수 에이전트 | ✅ classify → retrieve → analyze → rewrite → self-critic |
| 광고 카피 생성기 | ✅ 페르소나 기반 5개 변형 생성 + 필터링 |
| REST API | ✅ `POST /inspect`, `POST /generate` |
| Web UI | ✅ Next.js 13 + Tailwind, 두 탭 인터페이스 |
| 100문항 벤치마크 | ✅ F1 · 인용정확도 · FPR · 레이턴시 |
| Docker / Fly.io | ✅ 멀티스테이지 빌드, NRT 리전 배포 가능 |
| 테스트 | ✅ 140개 통과 (외부 I/O 없음) |

---

<!-- _class: cover -->

## 감사합니다

<br>

### Contact
- GitHub: `SunWook Kim`
- Email: `tjsdnr9@gmail.com`

<br>

> 이 프로젝트는 TechLabs 디지털 헬스케어 AdTech 팀에 합류하여  
> 실제 의료 광고 검수 파이프라인을 함께 만들고 싶다는  
> 포부로 제작되었습니다.
