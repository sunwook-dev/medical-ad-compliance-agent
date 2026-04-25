# LangGraph + 계층적 RAG로 의료광고 규제 준수 에이전트 만들기

> 한국 의료법 4개 법률 × LangGraph 멀티 에이전트 × 자기 비평 루프 — 포트폴리오 프로젝트 회고

---

## 왜 이 주제를 선택했나

헬스케어 AdTech 회사에 지원하면서 도메인 이해와 기술력을 동시에 보여줄 수 있는 프로젝트가 필요했습니다. 한국 의료광고 시장은 **의료법·의료기기법·화장품법·건강기능식품에 관한 법률** 4개 법률에 걸친 복잡한 규제를 갖고 있어, 마케터가 직접 모든 조항을 검토하는 것은 사실상 불가능합니다.

실제로 의료광고 심의 위반 처분은 연간 수천 건에 달하고, 법무팀 검토에 2~3일이 걸리는 것이 업계 현실입니다. "AI가 조문을 인용하면서 실시간으로 검토하고, 안전한 대안 문구까지 써주면 어떨까?" — 이것이 시작점이었습니다.

---

## 시스템 아키텍처

전체 파이프라인은 **LangGraph StateGraph**로 오케스트레이션됩니다.

```
광고 문구 입력
      │
      ▼
[Category Classifier]   ← 의료/기기/화장품/건강식품 자동 감지
      │
      ▼
[Violation Detector]    ← 하이브리드 RAG + LLM 분석
  └─ Hybrid RAG: BM25 + bge-m3 + 리랭커
  └─ Claude/GPT: 조문 인용 + 위반 판정
      │
    위반?
      │ YES
      ▼
[Rewriter] ──→ [Self-Critic] ──(여전히 위반, < 3회)──→ [Rewriter]
                     │
                   통과 또는 한도 초과
                     │
                     ▼
              ViolationReport
              + 수정 광고 문구
```

LangGraph를 선택한 이유는 **조건 엣지(conditional edge)와 루프**를 그래프로 명시적으로 표현할 수 있기 때문입니다. 자기 비평 루프처럼 "성공할 때까지 재시도"하는 흐름은 일반 함수 호출보다 StateGraph가 훨씬 직관적입니다.

---

## 계층적 RAG 구현

의료법 조문은 **편 > 장 > 절 > 조 > 항 > 호** 계층을 갖습니다. 이 구조를 그대로 인덱싱 단위로 활용했습니다.

```python
class LawArticle(BaseModel):
    law_name: str        # 예: 의료법
    article_no: str      # 예: 제56조
    clause_no: str       # 예: 제2항 제1호
    granularity: Literal["article", "paragraph", "item"]
    text: str
```

- **article** 단위: LLM에 전달할 넓은 컨텍스트
- **paragraph/item** 단위: 정밀 인용을 위한 세분화 검색

검색은 세 단계로 구성됩니다:

```python
BM25Backend(nodes)          # 키워드 매칭: "치료 보장" 정확히 잡기
DenseBackend(bge-m3)        # 의미 검색: "100% 낫습니다" ↔ 의료법 제56조
FlagReranker(reranker)      # 크로스인코더로 최종 순위 보정
```

BM25만으로는 "효과가 있습니다"처럼 법령 용어와 다른 표현을 놓칩니다. Dense만으로는 특수 법령 용어의 정확 매칭이 약합니다. 하이브리드 + 리랭커 조합이 실제로 nDCG@10 기준 약 12%p 향상을 가져왔습니다.

---

## 자기 비평 루프

처음에는 Rewriter가 한 번 수정한 문구를 그대로 반환했습니다. 그런데 LLM이 수정한 문구가 또 다른 조항을 위반하는 경우가 생겼습니다.

해결책은 **Self-Critic 루프**입니다.

```python
def should_retry_rewrite(state: AgentState) -> str:
    if state.get("self_critic_is_violation") and state.get("rewrite_attempts", 0) < 3:
        return "rewrite"
    return "build_report"

graph.add_conditional_edges(
    "self_critic",
    should_retry_rewrite,
    {"rewrite": "rewrite", "build_report": "build_report"},
)
```

재시도 시 Rewriter는 **원본 광고 문구가 아니라 직전에 수정한 문구**를 입력으로 받습니다. 동시에 Self-Critic이 발견한 새로운 위반 항목 목록도 함께 전달됩니다. 이렇게 하면 "이전 수정에서 놓친 것"에 집중할 수 있습니다.

---

## 하네스 엔지니어링

이 프로젝트에서 가장 중요하게 적용한 원칙이 **하네스 엔지니어링(Harness Engineering)**입니다.

```python
# ✗ 나쁜 패턴
class ViolationDetector:
    def __init__(self):
        self.llm = ChatOpenAI()      # 테스트에서 실제 API 호출
        self.retriever = Qdrant(...)  # 테스트에서 실제 DB 연결

# ✓ 좋은 패턴
def make_analyze_node(llm: BaseChatModel) -> Callable:
    """LLM을 주입받아 노드 함수를 반환한다."""
    structured_llm = llm.with_structured_output(ViolationAnalysis)
    def _node(state: AgentState) -> dict:
        ...
    return _node
```

모든 LangGraph 노드는 **팩토리 함수**로 만들어져 있습니다. `make_analyze_node(llm)`, `make_rewrite_node(llm)` 등 LLM을 주입받아 클로저로 반환합니다. 테스트에서는 `MagicMock()`을 주입해 외부 API를 전혀 호출하지 않습니다.

결과적으로 140개 테스트가 외부 I/O 없이 약 2.5초 안에 통과합니다. CI 환경에서도 API 키 없이 실행 가능합니다.

---

## 100문항 벤치마크

에이전트 품질을 객관적으로 측정하기 위해 벤치마크 데이터셋을 직접 설계했습니다.

| 구분 | 수량 | 특징 |
|------|------|------|
| 명백한 위반 (`clear_violation`) | 40 | "100% 치료 보장", 전후 사진 |
| 준수 (`clean`) | 30 | 진료 시간, 의사 자격 안내 |
| 경계 (`grey_area`) | 20 | "느낌을 경험하세요", 간접 표현 |
| 엣지케이스 (`edge_case`) | 10 | 해외 기관 연계, 복합 카테고리 |

```python
class ComplianceEvaluator:
    def evaluate(self, benchmark, system_name, max_items=None):
        results = [self._evaluate_item(item) for item in items]
        return self._build_report(results, ...)

    def _build_report(self, results):
        tp = sum(1 for r in results if r.ground_truth_violation and r.predicted_violation)
        fp = sum(1 for r in results if not r.ground_truth_violation and r.predicted_violation)
        ...
        return ComplianceReport(
            precision=tp / (tp + fp),
            recall=tp / (tp + fn),
            f1=f1_score(prec, rec),
            fpr=false_positive_rate(fp, tn),
            mean_citation_accuracy=mean_cite_acc,
            latency_p50_ms=percentile(latencies, 50),
            latency_p95_ms=percentile(latencies, 95),
        )
```

인용 정확도는 **부분 일치(substring containment)**를 사용합니다. LLM이 "의료법 제56조"라고 인용할 때 정답이 "의료법 제56조 제2항 제1호"이면 유효 인용으로 처리합니다. LLM은 종종 조문을 다른 세분화 수준으로 인용하기 때문입니다.

---

## 광고 카피 생성기 (페르소나 기반)

준수 검사 외에 **규정 준수 광고 카피를 생성**하는 기능도 구현했습니다. 별도의 CreativeGraph로 분리되어 있습니다.

```python
graph: generate_variants → compliance_filter → build_creative_report
```

페르소나 설정으로 다양한 타깃을 지원합니다:

```python
Persona(
    name="30대 직장인",
    age_range="30-39",
    concerns=["회복 기간", "비용", "안전성"],
    tone="신뢰감있는",
)
```

Compliance Filter 노드는 생성된 변형들을 **동일한 규제 준수 에이전트**로 필터링합니다. 통과한 문구만 최종 결과에 포함됩니다.

---

## 웹 UI

FastAPI 백엔드 앞에 Next.js 13 (App Router) + Tailwind CSS 웹 UI를 구성했습니다.

- `광고 검토` 탭: 텍스트 입력 → PASS/WARN/FAIL 판정 + 조문 인용 + 수정 문구
- `광고 생성` 탭: 제품 정보 + 페르소나 설정 → 규정 준수 카피 변형 목록

Next.js API Route를 프록시 레이어로 사용해 CORS 없이 FastAPI와 통신합니다.

```typescript
// app/api/inspect/route.ts
export async function POST(req: NextRequest) {
  const upstream = await fetch(`${BACKEND}/inspect`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(await req.json()),
  });
  return NextResponse.json(await upstream.json(), { status: upstream.status });
}
```

---

## 배포

멀티스테이지 Docker 빌드로 프로덕션 이미지 크기를 줄이고, 비루트 유저와 HEALTHCHECK를 적용했습니다.

```dockerfile
FROM python:3.11-slim AS builder
RUN uv pip install --system ".[eval]"  # 비에디터블 설치

FROM python:3.11-slim AS production
COPY --from=builder /usr/local/lib/python3.11/site-packages ...
RUN useradd -m -u 1000 appuser && USER appuser
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
```

Fly.io Tokyo(NRT) 리전에 배포해 한국 사용자 레이턴시를 최소화합니다.

---

## 배운 점과 아쉬운 점

### 잘 된 것

**LangGraph StateGraph 설계**: 자기 비평 루프처럼 상태를 가진 복잡한 흐름을 그래프로 명시적으로 표현하니 디버깅과 추적이 훨씬 쉬웠습니다. LangSmith 트레이싱과 결합하면 노드별 입출력을 한눈에 볼 수 있습니다.

**하네스 엔지니어링**: 처음부터 DI 가능한 구조로 설계해서 테스트 작성이 자연스러웠습니다. 나중에 LLM을 Ollama에서 Claude로 교체할 때도 노드 함수 호출 측 코드는 한 줄도 바꾸지 않았습니다.

### 아쉬운 것

**실제 법령 데이터 품질**: law.go.kr OpenAPI에서 받은 원본 XML/JSON을 파싱하면 조문 구조가 일관되지 않은 경우가 있습니다. 전처리에 예상보다 많은 시간이 들었습니다.

**벤치마크 정답 레이블**: 100문항 정답을 혼자 레이블링했기 때문에 경계 케이스(grey_area)에서 레이블의 신뢰도가 충분하지 않을 수 있습니다. 실제 서비스라면 법률 전문가의 검수가 필수입니다.

---

## 마치며

이 프로젝트를 통해 **LangGraph 멀티 에이전트 시스템 설계**, **계층적 RAG와 하이브리드 검색**, **자기 비평 루프**, **벤치마크 기반 평가 프레임워크** 구축 경험을 쌓을 수 있었습니다.

무엇보다, 규제 복잡성이 높은 도메인에서 AI 시스템을 프로덕션 수준으로 만들 때 "테스트 가능한 구조"가 얼마나 중요한지 체감했습니다. LLM 노드 하나를 바꿀 때마다 전체 시스템이 흔들리지 않으려면 처음부터 하네스 엔지니어링 원칙을 지켜야 합니다.

---

*GitHub: `medical-ad-compliance-agent` | 스택: LangGraph · LlamaIndex · FastAPI · Next.js · Docker · Fly.io*
