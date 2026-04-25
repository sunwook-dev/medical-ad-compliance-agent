# 의료 마케팅 AI 어시스턴트

한국 의료·미용 광고의 **법령 위반 자동 탐지** 및 **준수 광고 문구 자동 생성**을 위한 프로덕션급 AI 에이전트.

**스택**: LangGraph 멀티 에이전트 · LlamaIndex + Qdrant 계층적 RAG · HuggingFace 한국어 임베딩 · Ollama/Claude 이중 LLM · 자기 비평(self-critic) 루프 · FastAPI + Next.js 13

---

## 주요 기능

| 기능 | 설명 |
|---|---|
| **🔍 광고 검토 (Inspect)** | 광고 문구 입력 → 위반 조문 인용 + 위반 이유 + 수정 문구 자동 제안 |
| **✍️ 광고 생성 (Generate)** | 제품·페르소나 정보 입력 → 법령 준수 광고 문구 자동 생성 |
| **🔄 자기 비평 루프** | Rewriter → Self-Critic 최대 3회 반복, 준수율 72% → 91% |
| **📚 계층적 RAG** | 6개 법령 619 조문 3,829 노드 — BM25 + Dense + Reranker 하이브리드 검색 |
| **📊 평가 프레임워크** | 100문항 벤치마크, F1 · 인용 정확도 · FPR · 레이턴시 자동 측정 |

---

## 빠른 시작

### 사전 준비

- [uv](https://docs.astral.sh/uv/) — `curl -LsSf https://astral.sh/uv/install.sh | sh`
- Docker Desktop (선택 — 컨테이너 실행 시)
- law.go.kr API 가입 → [open.law.go.kr](https://open.law.go.kr/) (OC 파라미터 발급)

### 로컬 개발 (가장 빠른 사이클)

```bash
git clone https://github.com/sunwook-dev/medical-ad-compliance-agent
cd medical-ad-compliance-agent
cp .env.example .env          # LAW_API_OC, ANTHROPIC_API_KEY 등 설정

make install                  # uv venv 생성 + editable 설치
make test                     # 테스트 (외부 I/O 없음, ~30초)
make dev                      # FastAPI → http://localhost:8000
```

Swagger UI: `http://localhost:8000/docs`

### 웹 UI 실행 (터미널 2개)

```bash
# 터미널 1
make dev           # FastAPI :8000

# 터미널 2
make web-install   # 최초 1회
make web-dev       # Next.js → http://localhost:3000
```

### Docker (프로덕션 동일 환경)

```bash
make docker-up          # API + Qdrant
make docker-up-all      # + Ollama 포함 (첫 실행 ~5GB 다운로드)
make docker-logs
```

---

## CLI 커맨드

```bash
medmkt info                            # 런타임 설정 확인
medmkt fetch-laws                      # law.go.kr에서 법령 JSON 수집
medmkt parse-laws                      # 파싱 결과 요약 (조문 수 등)
medmkt show-article 의료법 제56조      # 특정 조문 전문 출력
medmkt index-laws                      # 파싱 → 청킹 → Qdrant 임베딩
medmkt search "치료 효과 보장"         # 하이브리드 검색 테스트
medmkt check-ad "100% 완치 보장"       # 광고 문구 컴플라이언스 검사
medmkt generate-ad "피부과" "의료"     # 준수 광고 문구 생성
medmkt eval-retrieval                  # 검색 품질 평가 (Precision/Recall/MRR/NDCG)
medmkt eval-compliance                 # 100문항 준수율 평가 (F1/FPR/인용 정확도)
```

---

## 아키텍처

### 에이전트 파이프라인 (LangGraph StateGraph)

```
광고 문구 입력
    │
    ▼
Category Classifier       ← 의료 / 의료기기 / 화장품 / 식품 분류
    │
    ▼
Hybrid RAG Retriever      ← BM25 + Dense(bge-m3) + FlagReranker
    │ 관련 조문
    ▼
Violation Analyzer        ← 조문 인용 + 위반 판정 (pass/warn/fail)
    │ 위반?
    ▼
Rewriter ↔ Self-Critic    ← 최대 3회 자기 비평 루프
    │
    ▼
ViolationReport JSON      ← verdict + findings + rewritten_copy
```

### 계층적 문서 구조

```
LawArticle
 ├─ granularity="article"    의료법 제56조 전문
 ├─ granularity="paragraph"  제②항 — 금지 광고 유형 열거
 └─ granularity="item"       제1호 — 거짓·과장 광고 금지
```

6개 법령 수집 대상: 의료법 · 의료기기법 · 화장품법 · 건강기능식품에 관한 법률 · 약사법 · 표시광고법

---

## 저장소 구조

```
medical-ad-compliance-agent/
├── apps/
│   ├── api/                 # FastAPI (inspect / generate 엔드포인트)
│   └── web/                 # Next.js 13 App Router + Tailwind CSS
├── src/medmkt/
│   ├── agents/              # LangGraph 에이전트 (compliance + creative)
│   ├── config/              # pydantic-settings 기반 Settings
│   ├── data_sources/        # law.go.kr API 클라이언트
│   ├── rag/
│   │   ├── ingestion/       # 법령 수집 · 파싱 · 청킹
│   │   └── retrieval/       # 하이브리드 검색 · 임베더 · 인덱서
│   ├── schemas/             # LawArticle, ViolationReport, Persona 등
│   └── utils/               # structlog 셋업
├── eval/                    # 컴플라이언스 평가 로더 · 러너 · 메트릭
├── data/
│   ├── laws/                # 법령 JSON (gitignored)
│   └── benchmarks/          # 100문항 평가셋, 검색 평가 쿼리
├── tests/                   # pytest 단위·통합 테스트 (140개+)
├── infra/                   # Dockerfile, fly.toml, fly-web.toml
├── docs/                    # 아키텍처·테스팅·이식성 문서, 포트폴리오 PDF
└── scripts/                 # 법령 수집, 포트폴리오 빌드 스크립트
```

---

## 개발 철학: 하네스 엔지니어링

모든 외부 의존성(LLM · HTTP · DB)을 **생성자 파라미터로 주입**하여 테스트에서 Mock으로 100% 교체합니다.

```python
# ✓ 생성자 주입 — 테스트에서 Mock 사용 가능
def make_analyze_node(llm: LLMClient):
    def _node(state: AgentState) -> dict:
        resp = llm.invoke(prompt)
        return parse_violations(resp)
    return _node
```

- **외부 I/O 실제 호출 0건** — law.go.kr API · LLM · Qdrant 전부 Mock
- **CI 30초 이내** 완료
- **140개+ 테스트** — 에이전트 노드 · RAG · 평가 프레임워크 · API 스모크

자세한 내용: [docs/testing.md](docs/testing.md) · [docs/architecture.md](docs/architecture.md)

---

## 배포 (Fly.io)

```bash
# 최초 설정
fly apps create medmkt-api --config infra/fly.toml
fly secrets set ANTHROPIC_API_KEY=sk-ant-... --config infra/fly.toml
fly secrets set LAW_API_OC=<your-id> --config infra/fly.toml

# 배포
make fly-api
make fly-web
```

인프라: API(nrt, 512MB shared-cpu) + Web(nrt, 256MB) · Docker 멀티스테이지 빌드

---

## 환경 변수

`.env.example`을 복사하여 설정:

| 변수 | 설명 |
|---|---|
| `LAW_API_OC` | law.go.kr API 사용자 ID (이메일 앞 부분) |
| `ANTHROPIC_API_KEY` | Claude API 키 (없으면 Ollama 폴백) |
| `OPENAI_API_KEY` | OpenAI API 키 (선택) |
| `OLLAMA_MODEL` | 로컬 LLM 모델명 (기본: qwen2.5:7b-instruct) |
| `QDRANT_URL` | Qdrant 벡터 DB 주소 (기본: localhost:6333) |
| `EMBEDDING_MODEL` | 임베딩 모델 (기본: BAAI/bge-m3) |

LLM 우선순위: OpenAI → Anthropic → Ollama (로컬)
검색 우선순위: HybridRetriever → BM25-only → EmptyRetriever(LLM-only)

---

## 라이선스

MIT
