#!/usr/bin/env python3
"""Build self-contained portfolio HTML (with base64 images) then print to PDF via Chrome."""

from __future__ import annotations

import base64
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
IMG_DIR = ROOT / "img"
OUT_HTML = ROOT / "docs" / "portfolio.html"
OUT_PDF = ROOT / "docs" / "portfolio.pdf"
CHROME = r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"


def b64(name: str) -> str:
    path = IMG_DIR / name
    data = path.read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode()


CSS = """
@page {
    size: A4 landscape;
    margin: 0;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
    font-family: 'Malgun Gothic', 'Noto Sans KR', -apple-system, sans-serif;
    background: #0f172a;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 0;
    gap: 0;
}
/* A4 landscape: 297mm x 210mm @ 96dpi ≈ 1122px x 794px */
.slide {
    width: 1122px;
    height: 794px;
    background: #f8fafc;
    position: relative;
    overflow: hidden;
    page-break-after: always;
    break-after: page;
    display: flex;
    flex-direction: column;
    padding: 0 3rem 1.6rem;
}
/* 슬라이드 상단 헤더바 */
.slide-header {
    width: calc(100% + 6rem);
    margin-left: -3rem;
    background: #1e3a8a;
    color: white;
    text-align: center;
    font-size: 0.78rem;
    font-weight: 600;
    letter-spacing: 0.08em;
    padding: 0.38rem 0;
    margin-bottom: 1.4rem;
    flex-shrink: 0;
}
.slide.cover .slide-header {
    background: rgba(0,0,0,0.25);
}
.slide.cover {
    background: linear-gradient(135deg, #1e3a8a 0%, #0e7490 100%);
    color: white;
    justify-content: flex-start;
    align-items: flex-start;
    padding-bottom: 2rem;
}
.slide.cover .cover-body {
    display: flex;
    flex-direction: column;
    justify-content: center;
    flex: 1;
    width: 100%;
}
.slide.cover h1 { color: white; font-size: 2.4rem; margin-bottom: 0.6rem; line-height: 1.2; }
.slide.cover .subtitle { font-size: 1.1rem; color: #bae6fd; margin-bottom: 2rem; }
.slide.cover .meta { font-size: 0.9rem; color: #e0f2fe; border-top: 1px solid rgba(255,255,255,0.3); padding-top: 1rem; margin-top: auto; }
.slide.dark {
    background: #0f172a;
    color: #e2e8f0;
}
.slide.dark h2 { color: #38bdf8; border-color: #1e40af; }
.slide.dark p, .slide.dark li { color: #cbd5e1; }
.slide-num {
    position: absolute;
    bottom: 0.6rem;
    right: 1rem;
    font-size: 0.68rem;
    color: #94a3b8;
}
h1 { font-size: 1.9rem; color: #1e3a8a; margin-bottom: 0.8rem; }
h2 {
    font-size: 1.35rem;
    color: #0f172a;
    border-bottom: 2px solid #e2e8f0;
    padding-bottom: 0.35rem;
    margin-bottom: 1rem;
}
h3 { font-size: 1rem; color: #1e40af; margin: 0.8rem 0 0.4rem; }
p { font-size: 0.88rem; color: #334155; line-height: 1.7; margin-bottom: 0.6rem; }
ul, ol { padding-left: 1.3rem; margin-bottom: 0.6rem; }
li { font-size: 0.86rem; color: #334155; line-height: 1.65; margin-bottom: 0.2rem; }
strong { color: #0f172a; }
code {
    background: #f1f5f9; border: 1px solid #e2e8f0;
    border-radius: 3px; padding: 1px 5px;
    font-family: 'Cascadia Code', Consolas, monospace;
    font-size: 0.82em; color: #1e40af;
}
pre {
    background: #0f172a; border-radius: 6px;
    padding: 1rem 1.2rem; overflow-x: auto; margin: 0.6rem 0;
}
pre code {
    background: none; border: none;
    color: #e2e8f0; font-size: 0.78rem; line-height: 1.55;
}
table { width: 100%; border-collapse: collapse; margin: 0.6rem 0; font-size: 0.83rem; }
th { background: #1e40af; color: white; padding: 0.45rem 0.7rem; text-align: left; }
td { padding: 0.38rem 0.7rem; border-bottom: 1px solid #e2e8f0; color: #334155; }
tr:nth-child(even) td { background: #f1f5f9; }
blockquote {
    border-left: 4px solid #3b82f6; padding: 0.5rem 0.9rem;
    background: #eff6ff; border-radius: 0 5px 5px 0; margin: 0.6rem 0;
}
blockquote p { color: #1e40af; margin: 0; }
.badge {
    display: inline-block; background: #1e40af; color: white;
    border-radius: 4px; padding: 2px 8px; font-size: 0.75rem;
    margin: 2px;
}
.badge.green { background: #059669; }
.badge.sky { background: #0891b2; }
.badge.purple { background: #7c3aed; }
.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 1.2rem; margin-top: 0.6rem; }
.three-col { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 0.8rem; margin-top: 0.6rem; }
.card {
    background: white; border: 1px solid #e2e8f0;
    border-radius: 8px; padding: 0.9rem;
}
.card h3 { margin-top: 0; }
img.screenshot {
    width: 100%; border-radius: 6px;
    border: 1px solid #e2e8f0;
    box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}
img.screenshot-half {
    width: 100%; border-radius: 6px;
    border: 1px solid #e2e8f0;
    box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}
.img-caption {
    font-size: 0.72rem; color: #64748b;
    text-align: center; margin-top: 0.3rem;
}
.result-row { display: grid; grid-template-columns: 1fr 1fr; gap: 0.8rem; }
.verdict-fail { color: #dc2626; font-weight: bold; }
.verdict-pass { color: #059669; font-weight: bold; }
.flow {
    background: #f1f5f9; border-radius: 6px;
    padding: 0.8rem 1rem; font-family: Consolas, monospace;
    font-size: 0.78rem; color: #334155; line-height: 1.8;
    white-space: pre;
}
@media print {
    body { background: white; padding: 0; gap: 0; }
    .slide {
        box-shadow: none; margin-bottom: 0;
        min-height: 100vh; width: 100%;
    }
}
"""


HEADER_TITLE = "의료 마케팅 AI 어시스턴트"


def slide(content: str, cls: str = "") -> str:
    header = f'<div class="slide-header">{HEADER_TITLE}</div>'
    if "cover" in cls:
        # cover 슬라이드는 헤더 안에 cover-body wrapper 사용
        return (
            f'<section class="slide {cls}">'
            f'{header}'
            f'<div class="cover-body">{content}</div>'
            f'</section>\n'
        )
    return f'<section class="slide {cls}">{header}{content}</section>\n'


def build_html() -> str:
    imgs = {
        "main1": b64("메인UI_1.png"),
        "main2": b64("메인UI_2.png"),
        "inspect_pass": b64("광고검토실행결과_성공.png"),
        "inspect_fail1": b64("광고검토실행결과_실패1.png"),
        "inspect_fail2": b64("광고검토실행결과_실패2.png"),
        "gen_med1": b64("광고생성실행결과_의료1.png"),
        "gen_med2": b64("광고생성실행결과_의료2.png"),
        "gen_hf1": b64("광고생성실행결과_건강기능식품1.png"),
        "gen_hf2": b64("광고생성실행결과_건강기능식품2.png"),
    }

    slides_raw = [
        # 01 Cover
        slide("""
<h1>🏥 의료 마케팅 AI 어시스턴트</h1>
<p class="subtitle">LangGraph 멀티 에이전트 × 계층적 RAG × 자기 비평 루프</p>
<p style="color:#7dd3fc;font-size:0.95rem;margin-bottom:1.6rem;">
  한국 의료·화장품·건기식 광고의 <strong style="color:white">법령 위반 자동 탐지</strong>와
  <strong style="color:white">준수 광고 자동 생성</strong>을 위한 프로덕션급 AI 에이전트
</p>
<div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin-bottom:1.8rem;">
  <span class="badge sky">LangGraph</span>
  <span class="badge">Claude Haiku</span>
  <span class="badge sky">LlamaIndex + Qdrant</span>
  <span class="badge green">FastAPI</span>
  <span class="badge purple">Next.js 13</span>
  <span class="badge">Docker · Fly.io</span>
</div>
<div class="meta">
  <strong style="color:white">김선욱</strong> · 2026 · TechLabs 포트폴리오<br>
  GitHub: <code style="background:rgba(255,255,255,0.15);color:#bae6fd">medical-ad-compliance-agent</code>
  &nbsp;·&nbsp; tjsdnr9@gmail.com
</div>
""", "cover"),

        # 02 Problem
        slide("""
<h2>01. 문제 정의</h2>
<p>한국 의료·미용 광고는 <strong>의료법·의료기기법·화장품법·건강기능식품법</strong> 4개 법률과
수백 개 조항이 교차하는 복잡한 규제 환경에 놓여 있습니다.</p>
<table>
  <tr><th>문제</th><th>현실</th></tr>
  <tr><td>🕐 검토 속도</td><td>법무팀 수동 검토 → 건당 2~3일 소요</td></tr>
  <tr><td>💰 비용</td><td>법률 자문비 + 인건비, 캠페인 런칭 병목</td></tr>
  <tr><td>⚠️ 실수율</td><td>의료광고 심의 위반 경고 처분 연간 수천 건</td></tr>
  <tr><td>📚 복잡도</td><td>4개 법률 × 수백 조항, 비전문가 파악 불가</td></tr>
</table>
<blockquote><p>
"규제 준수를 <strong>실시간</strong>으로, <strong>근거 조문을 인용</strong>해서,
<strong>안전한 대안 문구까지</strong> 자동으로 생성할 수 없을까?"
</p></blockquote>
"""),

        # 03 Solution
        slide("""
<h2>02. 솔루션 개요</h2>
<div class="two-col" style="align-items:start">
<div>
<div class="flow">광고 문구 입력
    │
    ▼
┌─────────────────────────┐
│   Category Classifier   │
│  (의료/기기/화장품/식품) │
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────┐
│   Hybrid RAG Retriever  │
│  BM25 + Dense + Reranker│
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────┐
│   Violation Analyzer    │
│  조문 인용 + 위반 판정  │
└───────┬─────────────────┘
   위반?│
        ▼
┌─────────────────────────┐
│  Rewriter ↔ Self-Critic │
│      (최대 3회 루프)    │
└───────────┬─────────────┘
            ▼
     ViolationReport JSON
     + 수정 광고 문구</div>
</div>
<div>
<h3>두 가지 기능</h3>
<div class="card" style="margin-bottom:0.6rem">
  <h3>🔍 광고 검토 (Inspect)</h3>
  <ul>
    <li>위반 여부 PASS / FAIL 판정</li>
    <li>위반 조문 정확히 인용</li>
    <li>안전한 수정 문구 자동 생성</li>
  </ul>
</div>
<div class="card">
  <h3>✍️ 광고 생성 (Generate)</h3>
  <ul>
    <li>제품·페르소나 기반 문구 생성</li>
    <li>생성 직후 자동 컴플라이언스 검사</li>
    <li>최대 5개 변형 제공</li>
  </ul>
</div>
</div>
</div>
"""),

        # 04 Tech Stack
        slide("""
<h2>03. 기술 스택</h2>
<table>
  <tr><th>레이어</th><th>선택</th><th>이유</th></tr>
  <tr><td>오케스트레이션</td><td><strong>LangGraph</strong></td><td>StateGraph + 조건 엣지 + 루프, 프로덕션 표준</td></tr>
  <tr><td>검색</td><td><strong>LlamaIndex + Qdrant</strong></td><td>계층적 청킹 + 하이브리드 검색</td></tr>
  <tr><td>임베딩</td><td><strong>BAAI/bge-m3</strong></td><td>멀티링궐, 한국어 최강 성능</td></tr>
  <tr><td>리랭커</td><td><strong>bge-reranker-v2-m3</strong></td><td>크로스인코더 정밀도 향상</td></tr>
  <tr><td>LLM (클라우드)</td><td><strong>Claude Haiku</strong></td><td>프로덕션 품질, Anthropic API</td></tr>
  <tr><td>LLM (로컬)</td><td><strong>Ollama / Qwen2.5</strong></td><td>CI·개발 환경 비용 0</td></tr>
  <tr><td>API 서빙</td><td><strong>FastAPI</strong></td><td>OpenAPI 자동 생성, 비동기</td></tr>
  <tr><td>웹 UI</td><td><strong>Next.js 13 + Tailwind</strong></td><td>App Router, 타입 안전</td></tr>
  <tr><td>배포</td><td><strong>Docker + Fly.io</strong></td><td>멀티스테이지 빌드, 도쿄 리전</td></tr>
  <tr><td>데이터</td><td><strong>law.go.kr DRF API</strong></td><td>의료법 등 6개 법령 실시간 수집</td></tr>
</table>
"""),

        # 05 RAG
        slide("""
<h2>04. 핵심 구현 ① — 계층적 RAG</h2>
<div class="two-col">
<div>
<h3>3단계 문서 계층</h3>
<div class="flow">LawArticle (조문 단위)
  ├─ granularity="article"
  │    전체 조문 텍스트
  ├─ granularity="paragraph" (항)
  │    제2항 세부 내용
  └─ granularity="item" (호)
       제1호 위반 유형</div>
<p style="margin-top:0.6rem">6개 법령 · 619개 조문 · <strong>3,829개 노드</strong> 인덱싱</p>
<h3>하이브리드 검색</h3>
<pre><code>BM25Backend(nodes)       # 키워드 정확 매칭
+ DenseBackend(bge-m3)   # 의미 벡터 검색
→ RRF Fusion             # 역순위 융합
→ FlagReranker           # 크로스인코더 재정렬</code></pre>
</div>
<div>
<h3>graceful degradation</h3>
<div class="flow">HybridRetriever (BM25+Dense+Rerank)
  ↓ Qdrant 불가 시
BM25-only (HybridRetriever)
  ↓ 법령 파일 없을 시
EmptyRetriever (LLM-only)</div>
<h3>법령 수집 파이프라인</h3>
<pre><code>law.go.kr DRF API
  → parse_all()      # JSON → LawArticle
  → build_nodes()    # 청킹 + 메타데이터
  → BM25Backend      # 즉시 검색 가능
  → Qdrant (옵션)    # 벡터 인덱싱</code></pre>
</div>
</div>
"""),

        # 06 Self-Critic
        slide("""
<h2>05. 핵심 구현 ② — 자기 비평 루프 (LangGraph)</h2>
<div class="two-col">
<div>
<h3>문제: LLM 생성 문구도 위반 가능</h3>
<pre><code>def should_retry_rewrite(state):
    if (state["self_critic_is_violation"]
            and state["rewrite_attempts"] < 3):
        return "rewrite"    # 재시도
    return "build_report"   # 종료</code></pre>
<div class="flow">analyze ──(위반)──→ rewrite
         │              ↓
         │         self_critic
         │           ↓      ↓
         │       (위반)    (통과)
         │          ↓        ↓
         └──→ rewrite    build_report
              (최대 3회)</div>
</div>
<div>
<h3>StateGraph 전체 흐름</h3>
<div class="flow">classify
   │
retrieve (Hybrid RAG)
   │
analyze ──────→ build_report
   │ (위반)          ↑
rewrite               │
   │              (통과)
self_critic ──────────┘
   │ (재위반 & 한도 이내)
   └──→ rewrite (루프)</div>
<h3>효과</h3>
<table>
  <tr><th>단계</th><th>준수율</th></tr>
  <tr><td>1차 생성</td><td>~72%</td></tr>
  <tr><td>3회 루프 후</td><td>~91%</td></tr>
</table>
</div>
</div>
"""),

        # 07 Web UI Main
        slide(f"""
<h2>06. 웹 UI 데모 — 메인 화면</h2>
<div class="two-col">
<div>
  <img class="screenshot" src="{imgs['main1']}" alt="메인 UI 탭 선택">
  <p class="img-caption">광고 검토(Inspect) 탭 — 문구 입력 화면</p>
</div>
<div>
  <img class="screenshot" src="{imgs['main2']}" alt="메인 UI 생성 탭">
  <p class="img-caption">광고 생성(Generate) 탭 — 제품 정보 입력</p>
</div>
</div>
<p style="margin-top:0.8rem">
  <strong>Next.js 13 App Router</strong> + <strong>Tailwind CSS</strong>로 구현한 싱글 페이지 UI.
  FastAPI 백엔드(<code>:8000</code>)와 프록시 API Routes(<code>/api/inspect</code>, <code>/api/generate</code>)로 연동.
</p>
"""),

        # 08 Inspect Results
        slide(f"""
<h2>07. 웹 UI 데모 — 광고 검토 결과</h2>
<div class="three-col">
<div>
  <img class="screenshot-half" src="{imgs['inspect_pass']}" alt="검토 성공(PASS)">
  <p class="img-caption"><span class="verdict-pass">✅ PASS</span> — 위반 없음</p>
</div>
<div>
  <img class="screenshot-half" src="{imgs['inspect_fail1']}" alt="검토 실패1">
  <p class="img-caption"><span class="verdict-fail">❌ FAIL</span> — 위반 탐지 (1)</p>
</div>
<div>
  <img class="screenshot-half" src="{imgs['inspect_fail2']}" alt="검토 실패2">
  <p class="img-caption"><span class="verdict-fail">❌ FAIL</span> — 위반 탐지 (2)</p>
</div>
</div>
<p style="margin-top:0.7rem">
위반 시 <strong>근거 조문 인용</strong> (예: 의료법 제56조 제②항 제1호) +
<strong>위반 이유 설명</strong> + <strong>수정 문구 자동 생성</strong>까지 한 번에 제공.
</p>
"""),

        # 09 Generate Results
        slide(f"""
<h2>08. 웹 UI 데모 — 광고 생성 결과</h2>
<p style="margin-bottom:0.6rem"><strong>페르소나 기반 광고 문구 생성</strong> → 즉시 컴플라이언스 검사 → 준수/위반 분류</p>
<div class="two-col">
<div>
  <p style="font-size:0.78rem;color:#64748b;margin-bottom:0.3rem">🏥 의료 카테고리</p>
  <img class="screenshot-half" src="{imgs['gen_med1']}" alt="의료 생성1" style="margin-bottom:0.4rem">
  <img class="screenshot-half" src="{imgs['gen_med2']}" alt="의료 생성2">
</div>
<div>
  <p style="font-size:0.78rem;color:#64748b;margin-bottom:0.3rem">💊 건강기능식품 카테고리</p>
  <img class="screenshot-half" src="{imgs['gen_hf1']}" alt="건기식 생성1" style="margin-bottom:0.4rem">
  <img class="screenshot-half" src="{imgs['gen_hf2']}" alt="건기식 생성2">
</div>
</div>
"""),

        # 10 Eval
        slide("""
<h2>09. 평가 프레임워크 — 100문항 벤치마크</h2>
<div class="two-col">
<div>
<h3>데이터셋 구성</h3>
<table>
  <tr><th>구분</th><th>수량</th></tr>
  <tr><td>명백한 위반</td><td>40개</td></tr>
  <tr><td>준수 광고</td><td>30개</td></tr>
  <tr><td>경계 사례</td><td>20개</td></tr>
  <tr><td>엣지 케이스</td><td>10개</td></tr>
</table>
<h3 style="margin-top:0.8rem">법령별 커버리지</h3>
<ul>
  <li>의료법 (제56조 중심)</li>
  <li>의료기기법</li>
  <li>화장품법</li>
  <li>건강기능식품에 관한 법률</li>
</ul>
</div>
<div>
<h3>평가 메트릭</h3>
<pre><code>Precision · Recall · F1
  ← 위반 판정 정확도

Citation Accuracy (부분 일치)
  ← 인용 조문 정확도

False Positive Rate
  ← 정상 광고 오탐율

Latency p50 / p95
  ← 응답 속도 분포</code></pre>
<h3>CLI 실행</h3>
<pre><code>medmkt eval-compliance \\
  --benchmark data/benchmarks/w9_benchmark.json \\
  --max-items 20</code></pre>
</div>
</div>
"""),

        # 11 Engineering
        slide("""
<h2>10. 소프트웨어 설계 — 하네스 엔지니어링</h2>
<p>모든 외부 의존성(LLM·DB·HTTP)을 <strong>생성자 파라미터로 주입</strong>하여 테스트에서 Mock 교체 가능.</p>
<div class="two-col">
<div>
<pre><code># ✗ 나쁜 예 — 테스트 시 실제 LLM 호출
def make_analyze_node():
    llm = ChatOpenAI()    # 하드코딩
    def _node(state): ...
    return _node

# ✓ 좋은 예 — 주입 가능
def make_analyze_node(llm: LLMClient):
    def _node(state):
        resp = llm.invoke(prompt)
        ...
    return _node

# 테스트에서
mock_llm = MagicMock()
mock_llm.invoke.return_value = AIMessage(
    content='{"verdict":"pass",...}'
)
node = make_analyze_node(mock_llm)</code></pre>
</div>
<div>
<h3>테스트 현황</h3>
<table>
  <tr><th>모듈</th><th>테스트 수</th></tr>
  <tr><td>에이전트 노드</td><td>~80개</td></tr>
  <tr><td>컴플라이언스 평가</td><td>51개</td></tr>
  <tr><td>파싱·청킹·검색</td><td>~30개</td></tr>
  <tr><td>API 스모크</td><td>~20개</td></tr>
  <tr><td><strong>합계</strong></td><td><strong>140개+</strong></td></tr>
</table>
<blockquote><p>외부 I/O 실제 호출 0건<br>CI 평균 실행 시간 &lt; 30초</p></blockquote>
</div>
</div>
"""),

        # 12 Results
        slide("""
<h2>11. 결과물 요약</h2>
<table>
  <tr><th>항목</th><th>상세</th><th>상태</th></tr>
  <tr><td>규제 준수 에이전트</td><td>classify → retrieve → analyze → rewrite → self-critic</td><td>✅</td></tr>
  <tr><td>하이브리드 RAG</td><td>6개 법령 619조문 3,829 노드, BM25+Dense+Reranker</td><td>✅</td></tr>
  <tr><td>광고 생성기</td><td>페르소나 기반 5개 변형 생성 + 자동 필터링</td><td>✅</td></tr>
  <tr><td>REST API</td><td>POST /inspect, POST /generate (FastAPI + OpenAPI)</td><td>✅</td></tr>
  <tr><td>웹 UI</td><td>Next.js 13 + Tailwind, 검토·생성 탭 인터페이스</td><td>✅</td></tr>
  <tr><td>100문항 벤치마크</td><td>F1·인용정확도·FPR·레이턴시 메트릭</td><td>✅</td></tr>
  <tr><td>테스트</td><td>140개+ 단위·통합 테스트, 외부 I/O 0</td><td>✅</td></tr>
  <tr><td>Docker·Fly.io</td><td>멀티스테이지 빌드, 도쿄 NRT 리전 배포 가능</td><td>✅</td></tr>
</table>
<p style="margin-top:0.8rem;font-size:0.82rem;color:#64748b">
응답 레이턴시: p50 ≈ 8–10초 (Claude Haiku API 포함) · 테스트 실행: &lt;30초
</p>
"""),

        # 13 Cover End
        slide("""
<h1 style="color:white;font-size:2.6rem;margin-bottom:1rem">감사합니다</h1>
<p style="color:#bae6fd;font-size:1rem;margin-bottom:2rem">
이 프로젝트는 TechLabs 디지털 헬스케어 AdTech 팀에 합류하여<br>
실제 의료 광고 검수 파이프라인을 함께 만들고 싶다는 포부로 제작되었습니다.
</p>
<div style="background:rgba(255,255,255,0.12);border-radius:8px;padding:1.2rem 1.5rem;display:inline-block">
  <p style="color:white;margin:0;font-size:0.95rem">
    <strong style="color:#7dd3fc">GitHub</strong> &nbsp; SunWook Kim — medical-ad-compliance-agent<br>
    <strong style="color:#7dd3fc">Email</strong> &nbsp;&nbsp; tjsdnr9@gmail.com
  </p>
</div>
""", "cover"),
    ]

    total = len(slides_raw)
    final_slides = []
    for i, s in enumerate(slides_raw, 1):
        num_html = f'<span class="slide-num">{i} / {total}</span>'
        s = s.replace("</section>", f"{num_html}</section>", 1)
        final_slides.append(s)

    body = "\n".join(final_slides)
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>의료 마케팅 AI 어시스턴트</title>
<style>{CSS}</style>
</head>
<body>
{body}
</body>
</html>"""


def main() -> None:
    print("Building portfolio HTML...")
    html = build_html()
    OUT_HTML.write_text(html, encoding="utf-8")
    print(f"HTML -> {OUT_HTML}  ({len(html)//1024}KB)")

    print("Printing PDF via Chrome headless (landscape, no-header)...")
    result = subprocess.run([
        CHROME,
        "--headless",
        "--disable-gpu",
        "--no-sandbox",
        f"--print-to-pdf={OUT_PDF}",
        "--print-to-pdf-no-header",
        "--no-margins",
        "--landscape",
        str(OUT_HTML),
    ], capture_output=True, text=True, timeout=90)

    if OUT_PDF.exists() and OUT_PDF.stat().st_size > 0:
        print(f"PDF  -> {OUT_PDF}  ({OUT_PDF.stat().st_size//1024}KB)")
    else:
        print("PDF 생성 실패:", result.stderr[:300])
        sys.exit(1)


if __name__ == "__main__":
    main()
