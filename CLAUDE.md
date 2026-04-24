# CLAUDE.md

이 파일은 Claude Code가 본 프로젝트에서 작업할 때 참조하는 가이드입니다.

## 프로젝트 개요

**medmkt** — 의료/미용 광고 규제 준수 에이전트 + 광고 크리에이티브 생성기.

- **목적**: 한국 의료법·의료기기법·화장품법 등에 근거하여 광고 문구의 위반 가능성을 탐지·설명하고, 안전한 대체 문구를 생성
- **스택**: LangGraph(오케스트레이션) · LlamaIndex+Qdrant(RAG) · FastAPI(서빙) · Ollama/Cloud LLM
- **데이터 소스**: law.go.kr OpenAPI (DRF), 위반 사례 DB, 행정 가이드라인

자세한 아키텍처는 [docs/architecture.md](docs/architecture.md) 참조.

## 핵심 명령어

```bash
make install        # uv venv 생성 + 의존성 설치
make test           # pytest 실행
make lint           # ruff 검사
make type           # mypy 타입 체크
make fmt            # ruff format + autofix
make run            # FastAPI 로컬 실행
make fetch-laws     # law.go.kr에서 법령 JSON 다운로드

# CLI (설치 후)
medmkt info                          # 런타임 설정 확인
medmkt fetch-laws                    # 법령 수집
medmkt parse-laws                    # 파싱 결과 요약
medmkt show-article 의료법 제56조    # 특정 조문 조회
```

## 디렉토리 구조

```
src/medmkt/
├── cli.py                 # Typer CLI 엔트리포인트
├── config/settings.py     # pydantic-settings 기반 환경 설정
├── schemas/regulation.py  # LawArticle 등 도메인 스키마
├── data_sources/          # 외부 API 클라이언트 (law_go_kr 등)
├── rag/
│   ├── ingestion/         # 파싱·청킹 (parse.py, chunking.py, laws.py)
│   └── retrieval/         # 하이브리드 검색, 리랭커
├── agents/                # LangGraph 노드 (추후)
└── utils/                 # 로깅 등

tests/
├── conftest.py            # 공용 픽스처
├── fixtures/              # 샘플 법령 JSON
└── test_*.py              # 단위·통합 테스트

apps/api/                  # FastAPI 앱
docs/                      # 아키텍처·테스팅 문서
```

## 하네스 엔지니어링 원칙 (필수)

본 프로젝트의 모든 신규 코드는 **harness engineering** 원칙을 따릅니다. 자세한 내용은 [docs/testing.md](docs/testing.md).

### 1. 의존성 주입 (Dependency Injection)

외부 의존성(HTTP 클라이언트, 파일 시스템, DB, LLM)은 **생성자 파라미터**로 주입하세요. 내부에서 하드코딩하지 않습니다.

```python
# ✗ 나쁜 예 — 테스트 시 실제 HTTP 호출 발생
class LawGoKrClient:
    def __init__(self):
        self._client = httpx.AsyncClient()

# ✓ 좋은 예 — 테스트에서 mock 주입 가능
class LawGoKrClient:
    def __init__(self, client: httpx.AsyncClient | None = None):
        self._client = client or httpx.AsyncClient()
        self._owns_client = client is None  # 외부 주입 시 닫지 않음
```

### 2. 관심사 분리 (Separation of Concerns)

- **비즈니스 로직**은 순수 함수로 — I/O·프레임워크에서 분리
- **CLI·API 레이어**는 얇은 래퍼 — `parse_all()` 같은 함수를 호출만
- **테스트는 비즈니스 로직을 직접 검증** — CLI·API를 거치지 않음

### 3. 테스트 더블 활용

- **AsyncMock** — 비동기 함수 (httpx, DB)
- **MagicMock** — 동기 함수·객체
- **@patch** — 모듈 레벨 함수·메서드 교체
- **conftest.py 픽스처** — 공용 테스트 데이터

```python
@pytest.fixture
def mock_client() -> AsyncMock:
    return AsyncMock(spec=httpx.AsyncClient)

async def test_search(mock_client):
    client = LawGoKrClient(oc="test", client=mock_client)
    mock_client.get.return_value = MagicMock(json=lambda: {"result": []})
    await client.search_law("의료법")
    mock_client.get.assert_called_once()
```

### 4. 외부 의존성 격리

테스트는 **실제 외부 서비스를 호출하지 않아야** 합니다:
- ✗ 실제 law.go.kr API 호출 → 느리고 불안정
- ✗ 실제 Qdrant·Ollama 실행 → CI에서 실패
- ✓ Mock·fake·로컬 픽스처 JSON 사용

선택적 의존성(llama-index 등)은 `pytest.importorskip`로 스킵 가능.

## 코드 스타일

- **Python 3.11+**, `from __future__ import annotations`
- **타입 힌트 필수** — 시그니처는 모두 타입 명시
- **Pydantic v2** 스키마 — 도메인 객체는 `BaseModel` 사용
- **structlog** — `logger.info("event_name", key=value)` 형태
- **ruff + mypy** — 커밋 전 `make lint type` 통과 확인
- **한글 식별자는 문자열/주석에만** — 변수·함수명은 영문

### 작성하지 않을 것

- 불필요한 주석 — 코드로 표현 가능한 것은 주석 없이
- 과도한 추상화 — YAGNI 원칙
- 방어적 오버코드 — 경계 밖에서의 validation 금지
- `*.md` 파일 — 사용자가 명시적으로 요청한 경우에만

## 테스트 작성 규칙

1. **새 함수·클래스**는 반드시 단위 테스트 동반
2. **외부 I/O 코드**는 DI 가능한 구조로 설계 후 mock으로 테스트
3. **픽스처는 `conftest.py`에** — 중복 제거
4. **한 테스트 = 한 관심사** — 여러 assertion 묶지 말 것
5. **테스트 이름은 의도를 명시** — `test_search_law_calls_correct_endpoint`

## 환경 변수

`.env`는 절대 커밋하지 않습니다. 신규 설정은:
1. `.env.example`에 추가 (기본값·주석 포함)
2. `src/medmkt/config/settings.py` `Settings` 클래스에 필드 추가
3. 필요한 곳에서 `get_settings()` 호출

## 작업 흐름

1. 기능 기획 시 **먼저 테스트 시그니처**를 작성 (TDD 성향)
2. **DI 가능한 인터페이스** 설계
3. 최소 구현 → 테스트 통과 → 리팩토링
4. `make lint type test` 통과 후 커밋
5. 변경이 크면 `docs/architecture.md` 업데이트

## 참고 문서

- [docs/architecture.md](docs/architecture.md) — 전체 아키텍처·기술 선택 이유
- [docs/testing.md](docs/testing.md) — 하네스 엔지니어링 상세 가이드
- [docs/portability.md](docs/portability.md) — 로컬·Docker·클라우드 이식성
- [README.md](README.md) — 셋업·실행 방법
