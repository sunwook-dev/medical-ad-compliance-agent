# 의료 마케팅 AI 어시스턴트 (Medical Marketing AI Assistant)

> 한국 의료/미용 광고 **규제 준수 검사기** + **광고 크리에이티브 생성기**.
> **TechLabs**(디지털 헬스케어 AdTech) 입사를 목표로 제작한 포트폴리오 프로젝트.
> 스택: LangGraph 멀티 에이전트 + LlamaIndex 계층적 RAG + HuggingFace 한국어 임베딩 +
> Ollama 로컬 추론 + 클라우드 LLM 폴백 + 자기 비평(self-critic) 루프.

상태: **W12 / 12 — 완성**. FastAPI + Next.js 웹 UI + Docker 멀티스테이지 빌드 + Fly.io 배포 + 100문항 벤치마크 + 포트폴리오 덱 + 블로그 포스트 모두 완료.

---

## 새 노트북에서 빠른 시작

### 0. 사전 준비물

어느 머신에서든 한 번만 설치:

- [uv](https://docs.astral.sh/uv/) — `curl -LsSf https://astral.sh/uv/install.sh | sh`
- Docker Desktop (Linux는 Docker Engine)
- Git

이게 전부입니다. Python은 `uv`가 자동으로 가져옵니다 (`.python-version`에 버전 고정).

### 1. 클론 & 환경 설정

```bash
git clone <your-remote-url> medmkt && cd medmkt
cp .env.example .env
# .env 편집: 최소한 LAW_API_OC 설정 (https://open.law.go.kr/ 가입 필요)
```

### 2. 실행 방법 선택

#### 방법 A — 로컬 venv (가장 빠른 개발 사이클)

```bash
make install           # uv venv 생성 + editable 설치
make test              # 스모크 테스트
make dev               # http://localhost:8000 에서 FastAPI 실행
```

http://localhost:8000/docs 에서 Swagger UI를 확인하세요.

#### 방법 A-2 — 웹 UI (Next.js, 별도 터미널)

FastAPI를 먼저 실행한 뒤 웹 UI를 기동합니다:

```bash
# 터미널 1 (FastAPI)
make dev          # http://localhost:8000

# 터미널 2 (Next.js)
make web-install  # 최초 1회만
make web-dev      # http://localhost:3000
```

웹 UI는 `광고 검토` 탭과 `광고 생성` 탭을 제공합니다.

#### 방법 B — 컨테이너 (프로덕션과 동일 환경, OS 독립적)

```bash
make docker-up         # api + qdrant 기동
make docker-up-all     # + ollama 포함 (첫 실행 시 ~5GB 다운로드)
make docker-logs
```

---

## CLI 사용법

설치 후 `medmkt` 커맨드를 사용할 수 있습니다:

```bash
medmkt info                          # 런타임 설정 확인
medmkt fetch-laws                    # law.go.kr에서 대상 법령 수집
medmkt parse-laws                    # 파싱 결과 요약 (조문 개수 등)
medmkt show-article 의료법 제56조    # 특정 조문을 전체 맥락과 함께 출력
```

---

## 저장소 구조

```
medmkt/
├── apps/
│   ├── api/                 # FastAPI 서버 (inspect / generate 엔드포인트)
│   └── web/                 # (예약) Next.js 데모 UI — W10
├── src/medmkt/
│   ├── agents/              # LangGraph 에이전트 — W5-W8
│   ├── config/              # pydantic-settings 기반 Settings
│   ├── data_sources/        # law.go.kr 클라이언트, 광고 심의 스크레이퍼
│   ├── rag/
│   │   ├── ingestion/       # 수집 + 청킹 + 인덱싱 (parse.py, chunking.py)
│   │   └── retrieval/       # 하이브리드 검색 (BM25 + dense + 리랭커)
│   ├── schemas/             # LawArticle, RegulationCase, ViolationReport
│   └── utils/               # structlog 셋업, 헬퍼
├── data/
│   ├── laws/                # 원본 법령 JSON (gitignore)
│   ├── cases/               # 수집한 위반 사례 (gitignore)
│   └── benchmarks/          # 100문항 평가셋 (커밋됨)
├── docs/                    # 아키텍처·테스팅·이식성 문서
├── eval/                    # 벤치마크 실행기 + 리포트
├── infra/                   # Dockerfile, Fly 설정 (추후)
├── tests/                   # pytest 단위·통합 테스트
├── scripts/
├── CLAUDE.md                # Claude Code 작업 가이드
└── pyproject.toml
```

큰 파일, 다운로드 가능한 것, 비밀 정보는 모두 gitignore 처리되어 있습니다. 저장소 자체는 작고 이식성이 높아
새 머신에서 클론 후 `make install`만 실행하면 전체 개발 환경이 재현됩니다.

## 데모 실행

```bash
bash scripts/demo.sh          # Docker로 api + web + qdrant 한 번에 기동
bash scripts/demo.sh --local  # 로컬 venv로 실행 (Docker 없이)
bash scripts/demo.sh --stop   # 종료
```

## Fly.io 클라우드 배포

```bash
# 최초 1회: flyctl 설치 후 로그인
brew install flyctl && fly auth login

# 앱 생성 (최초 1회)
fly apps create medmkt-api --config infra/fly.toml
fly apps create medmkt-web --config infra/fly-web.toml

# 시크릿 설정
fly secrets set ANTHROPIC_API_KEY=sk-ant-... --config infra/fly.toml
fly secrets set LAW_API_OC=<your-id> --config infra/fly.toml
fly secrets set BACKEND_URL=https://medmkt-api.fly.dev --config infra/fly-web.toml

# 배포
make fly-api
make fly-web
```

## 개발 철학: 하네스 엔지니어링

본 프로젝트는 **하네스 엔지니어링(harness engineering)** 원칙을 따릅니다:

- **의존성 주입** — 외부 의존성(HTTP 클라이언트, DB, LLM)은 생성자로 주입하여 mock 교체 가능
- **관심사 분리** — 비즈니스 로직과 CLI/API 레이어 분리
- **테스트 더블** — `AsyncMock`, `MagicMock`, `@patch`로 외부 I/O 없이 테스트
- **픽스처 공유** — `tests/conftest.py`에 공통 테스트 데이터 집중

자세한 내용은 [docs/testing.md](docs/testing.md)와 [CLAUDE.md](CLAUDE.md) 참조.

## 노트북 간 환경 이전

1. 기존 머신에서 `git push`.
2. 새 머신에서: uv + Docker 설치 → 클론 → `.env` 복사 → `make install` → `make test`.
3. LLM 상태(Ollama 모델, HF 임베딩) — `models_cache/`와 `~/.ollama/`에 캐시되며 둘 다 gitignore.
   첫 실행 시 재다운로드되지만 프로젝트 코드 변경은 필요 없습니다.

비밀 정보는 오직 `.env`로만 이동하며, 나머지는 Git에서 완전히 재현됩니다.

## 로드맵

- [x] W1 — 스캐폴딩
- [x] W2 — 법령 수집 + 계층적 청킹
- [x] W3 — 하이브리드 리트리버 (BM25 + bge-m3 + 리랭커)
- [x] W4 — 검색 품질 평가
- [x] W5 — 위반 탐지(Violation Detector) 에이전트
- [x] W6 — 재작성기(Rewriter) + 자기 비평(Self-Critic) 루프
- [x] W7 — 페르소나 + 카피 생성기 (서브 프로젝트)
- [x] W8 — 전체 LangGraph 워크플로 (카테고리 분류기 + LangSmith 트레이싱)
- [x] W9 — 100문항 벤치마크, F1 + 인용 정확도
- [x] W10 — 웹 UI (Next.js 13 · Tailwind CSS)
- [x] W11 — 배포 설정 (Docker 멀티스테이지 + Fly.io) + 데모 스크립트
- [x] W12 — 포트폴리오 덱 (`docs/portfolio.md`) + 블로그 포스트 (`docs/blog_post.md`)

## 라이선스

MIT
