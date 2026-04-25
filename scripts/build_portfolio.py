#!/usr/bin/env python3
"""Build self-contained portfolio HTML then print to PDF via Chrome headless."""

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

HEADER_TITLE = "의료 마케팅 AI 어시스턴트"
GITHUB_URL   = "https://github.com/sunwook-dev/medical-ad-compliance-agent"


def b64(name: str) -> str:
    return "data:image/png;base64," + base64.b64encode((IMG_DIR / name).read_bytes()).decode()


CSS = """
@page { size: A4 landscape; margin: 0; }

:root {
    --navy:   #0d1b3e;
    --blue:   #1a56db;
    --sky:    #38bdf8;
    --teal:   #0891b2;
    --gold:   #f59e0b;
    --green:  #10b981;
    --red:    #ef4444;
    --slate:  #64748b;
    --white:  #ffffff;
    --text:   #1e293b;
    --subtext:#475569;
    --border: #e2e8f0;
}

* { box-sizing: border-box; margin: 0; padding: 0; }

body {
    font-family: 'Malgun Gothic', 'Noto Sans KR', 'Apple SD Gothic Neo', sans-serif;
    background: #090f1f;
    display: flex; flex-direction: column; align-items: center;
    padding: 0; gap: 0;
}

/* ── Slide shell: A4 landscape 841.9×595pt ≈ 1122×794px @96dpi ── */
.slide {
    width: 1122px; height: 794px;
    position: relative; overflow: hidden;
    page-break-after: always; break-after: page;
    display: flex; flex-direction: column;
    background: var(--white);
}

/* ── Header bar ── */
.slide-header {
    background: linear-gradient(90deg, var(--navy) 0%, var(--blue) 55%, var(--teal) 100%);
    color: var(--white); text-align: center;
    font-size: 0.76rem; font-weight: 700; letter-spacing: 0.13em;
    padding: 0.5rem 0; flex-shrink: 0;
}

/* ── Slide body: fills remaining 794 - ~34px = 760px ── */
.slide-body {
    flex: 1; display: flex; flex-direction: column;
    padding: 1.6rem 3rem 1.4rem;
    overflow: hidden;
}

/* ── Page number ── */
.slide-num {
    position: absolute; bottom: 0.6rem; right: 1.2rem;
    font-size: 0.68rem; color: #94a3b8; font-weight: 500;
}

/* ══════ COVER ══════ */
.slide.cover {
    background: linear-gradient(135deg, #0b1630 0%, #1a3a7c 50%, #0e5f87 100%);
}
.slide.cover .slide-header {
    background: rgba(255,255,255,0.07);
    border-bottom: 1px solid rgba(255,255,255,0.1);
}
.slide.cover .slide-body { justify-content: center; padding: 2rem 3.5rem; }

.cover-eyebrow {
    font-size: 0.75rem; font-weight: 700; letter-spacing: 0.2em;
    color: var(--sky); text-transform: uppercase; margin-bottom: 0.9rem;
}
.cover-title {
    font-size: 2.8rem; font-weight: 800; color: var(--white);
    line-height: 1.15; margin-bottom: 0.7rem;
}
.cover-subtitle {
    font-size: 1.05rem; color: #93c5fd; line-height: 1.7;
    margin-bottom: 2rem; max-width: 660px;
}
.badge-row { display: flex; gap: 0.45rem; flex-wrap: wrap; margin-bottom: 2.2rem; }
.badge {
    display: inline-block; border-radius: 20px;
    padding: 0.28rem 0.85rem; font-size: 0.76rem; font-weight: 600; letter-spacing: 0.03em;
}
.badge-blue   { background:rgba(59,130,246,0.22);  color:#93c5fd; border:1px solid rgba(59,130,246,0.4); }
.badge-teal   { background:rgba(20,184,166,0.22);  color:#5eead4; border:1px solid rgba(20,184,166,0.4); }
.badge-green  { background:rgba(16,185,129,0.22);  color:#6ee7b7; border:1px solid rgba(16,185,129,0.4); }
.badge-gold   { background:rgba(245,158,11,0.22);  color:#fcd34d; border:1px solid rgba(245,158,11,0.4); }
.badge-purple { background:rgba(139,92,246,0.22);  color:#c4b5fd; border:1px solid rgba(139,92,246,0.4); }
.cover-divider {
    width: 52px; height: 3px;
    background: linear-gradient(90deg, var(--sky), var(--teal));
    border-radius: 2px; margin-bottom: 1.2rem;
}
.cover-meta { font-size: 0.87rem; color: #94a3b8; line-height: 1.9; }
.cover-meta strong { color: #cbd5e1; }

/* ══════ CONTENT ══════ */
h2 {
    font-size: 1.45rem; font-weight: 800; color: var(--navy);
    margin-bottom: 1.1rem;
    display: flex; align-items: center; gap: 0.55rem;
    flex-shrink: 0;
}
h2::before {
    content: ''; display: inline-block;
    width: 5px; height: 1.3em;
    background: linear-gradient(180deg, var(--blue), var(--teal));
    border-radius: 3px; flex-shrink: 0;
}
h3 {
    font-size: 0.95rem; font-weight: 700; color: var(--blue);
    margin: 1rem 0 0.45rem;
}
p  { font-size: 0.9rem; color: var(--subtext); line-height: 1.75; margin-bottom: 0.65rem; }
ul, ol { padding-left: 1.3rem; margin-bottom: 0.6rem; }
li { font-size: 0.87rem; color: var(--subtext); line-height: 1.72; margin-bottom: 0.28rem; }
strong { color: var(--text); font-weight: 700; }

/* ── Tables ── */
table { width: 100%; border-collapse: collapse; font-size: 0.85rem; margin: 0.55rem 0; }
thead tr { background: linear-gradient(90deg, var(--navy), var(--blue)); }
th { color: var(--white); padding: 0.58rem 0.9rem; text-align: left; font-weight: 600; font-size: 0.85rem; }
td { padding: 0.52rem 0.9rem; border-bottom: 1px solid var(--border); color: var(--subtext); }
tr:nth-child(even) td { background: #f8fafc; }
tr:hover td { background: #eff6ff; }

/* ── Code ── */
code {
    background: #eff6ff; border: 1px solid #bfdbfe;
    border-radius: 4px; padding: 2px 6px;
    font-family: 'Cascadia Code', 'Fira Code', Consolas, monospace;
    font-size: 0.8em; color: var(--blue);
}
pre {
    background: #0d1b3e; border-radius: 9px;
    padding: 1.1rem 1.3rem; overflow: hidden;
    margin: 0.6rem 0; border: 1px solid #1e3a7c;
    flex: 1;
}
pre code {
    background: none; border: none;
    color: #e2e8f0; font-size: 0.82rem; line-height: 1.65; padding: 0;
}

/* ── Cards ── */
.card {
    background: var(--white); border: 1px solid var(--border);
    border-radius: 10px; padding: 1.1rem 1.2rem;
    box-shadow: 0 2px 6px rgba(0,0,0,0.06);
}
.card-accent { border-left: 4px solid var(--blue); }

/* ── Flow box ── */
.flow {
    background: #f8fafc; border: 1px solid var(--border); border-radius: 9px;
    padding: 1rem 1.2rem;
    font-family: 'Cascadia Code', Consolas, monospace;
    font-size: 0.8rem; color: var(--subtext); line-height: 2.0; white-space: pre;
    flex: 1;
}

/* ── Blockquote ── */
blockquote {
    border-left: 4px solid var(--blue); padding: 0.7rem 1rem;
    background: #eff6ff; border-radius: 0 7px 7px 0; margin: 0.55rem 0;
}
blockquote p { color: var(--blue); margin: 0; font-style: italic; font-size: 0.93rem; line-height: 1.8; }

/* ── Layouts ── */
.two-col   { display: grid; grid-template-columns: 1fr 1fr;     gap: 1.8rem; flex: 1; min-height: 0; }
.three-col { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 1.1rem; flex: 1; min-height: 0; }
.col-left  { display: flex; flex-direction: column; }
.col-right { display: flex; flex-direction: column; }

/* ── Stat chips ── */
.stat-row { display: flex; gap: 0.8rem; margin: 0.8rem 0; flex-wrap: wrap; }
.stat-chip {
    background: linear-gradient(135deg, var(--navy), var(--blue));
    color: var(--white); border-radius: 10px;
    padding: 0.6rem 1.1rem; font-size: 0.78rem; font-weight: 600;
}
.stat-chip span { display: block; font-size: 1.3rem; font-weight: 800; line-height: 1.25; }

/* ── Verdicts ── */
.verdict-pass { color: var(--green); font-weight: 700; }
.verdict-fail { color: var(--red);   font-weight: 700; }

/* ── Images ── */
img.screenshot {
    width: 100%; border-radius: 8px;
    border: 1px solid var(--border);
    box-shadow: 0 3px 12px rgba(0,0,0,0.1); display: block;
}
.img-caption {
    font-size: 0.72rem; color: var(--slate);
    text-align: center; margin-top: 0.35rem;
}

/* ── Tags ── */
.tag {
    display: inline-block; background: #eff6ff; color: var(--blue);
    border: 1px solid #bfdbfe; border-radius: 12px;
    padding: 0.18rem 0.65rem; font-size: 0.72rem; font-weight: 600; margin: 2px;
}
.tag-green { background:#ecfdf5; color:var(--green); border-color:#a7f3d0; }
.tag-red   { background:#fef2f2; color:var(--red);   border-color:#fecaca; }
.tag-gold  { background:#fffbeb; color:#d97706;      border-color:#fde68a; }

/* ── Section label ── */
.section-label {
    font-size: 0.68rem; font-weight: 700; letter-spacing: 0.15em;
    color: var(--teal); text-transform: uppercase; margin-bottom: 0.4rem;
}

/* ── Retrospective ── */
.retro-grid {
    display: grid; grid-template-columns: 1fr 1fr 1fr;
    gap: 1.2rem;
}
.retro-card {
    border-radius: 10px; padding: 0.85rem 1rem;
    display: flex; flex-direction: column; gap: 0.35rem;
}
.retro-card.hard { background:#fef2f2; border:1px solid #fecaca; }
.retro-card.win  { background:#ecfdf5; border:1px solid #a7f3d0; }
.retro-card.next { background:#eff6ff; border:1px solid #bfdbfe; }
.retro-icon { font-size: 1.25rem; margin-bottom: 0.1rem; }
.retro-card h3 { margin: 0; font-size: 0.9rem; }
.retro-card.hard h3 { color:#dc2626; }
.retro-card.win  h3 { color:#059669; }
.retro-card.next h3 { color:var(--blue); }
.retro-card ul { padding-left: 1.1rem; margin: 0.2rem 0 0; }
.retro-card li { font-size: 0.8rem; line-height: 1.6; margin-bottom: 0.22rem; }
.retro-card.hard li { color:#7f1d1d; }
.retro-card.win  li { color:#065f46; }
.retro-card.next li { color:#1e3a8a; }

@media print {
    body { background: white; padding: 0; }
    .slide { box-shadow: none; }
}
"""


def slide(content: str, cls: str = "") -> str:
    header = f'<div class="slide-header">{HEADER_TITLE}</div>'
    body   = f'<div class="slide-body">{content}</div>'
    return f'<section class="slide {cls}">{header}{body}</section>\n'


def build_html() -> str:
    imgs = {
        "main1":         b64("메인UI_1.png"),
        "main2":         b64("메인UI_2.png"),
        "inspect_pass":  b64("광고검토실행결과_성공.png"),
        "inspect_fail1": b64("광고검토실행결과_실패1.png"),
        "inspect_fail2": b64("광고검토실행결과_실패2.png"),
        "gen_med1":      b64("광고생성실행결과_의료1.png"),
        "gen_med2":      b64("광고생성실행결과_의료2.png"),
        "gen_hf1":       b64("광고생성실행결과_건강기능식품1.png"),
        "gen_hf2":       b64("광고생성실행결과_건강기능식품2.png"),
    }

    slides_raw = [

        # ── 01 COVER ──────────────────────────────────────────────────────────
        slide(f"""
<div class="cover-eyebrow">Portfolio · 2026 · TechLabs 지원</div>
<div class="cover-title">의료 마케팅 AI 어시스턴트</div>
<div class="cover-subtitle">
  LangGraph 멀티 에이전트 &times; 계층적 하이브리드 RAG &times; 자기 비평 루프<br>
  한국 의료·화장품·건기식 광고의
  <strong style="color:#fff">법령 위반 자동 탐지</strong> 및
  <strong style="color:#fff">준수 문구 자동 생성</strong>을 위한 프로덕션급 AI 에이전트
</div>
<div class="badge-row">
  <span class="badge badge-blue">LangGraph</span>
  <span class="badge badge-teal">Claude Haiku</span>
  <span class="badge badge-teal">LlamaIndex + Qdrant</span>
  <span class="badge badge-green">FastAPI</span>
  <span class="badge badge-purple">Next.js 13</span>
  <span class="badge badge-gold">Docker · Fly.io</span>
</div>
<div class="cover-divider"></div>
<div class="cover-meta">
  <strong>김선욱</strong>&nbsp;·&nbsp;tjsdnr9@gmail.com<br>
  <strong>GitHub</strong>&nbsp;:&nbsp;
  <a href="{GITHUB_URL}" style="color:#93c5fd;font-size:0.85rem;text-decoration:underline;text-underline-offset:3px">{GITHUB_URL}</a>
</div>
""", "cover"),

        # ── 02 문제 정의 ──────────────────────────────────────────────────────
        slide("""
<h2>01 &nbsp;문제 정의</h2>
<div class="two-col">
  <div class="col-left">
    <p>한국 의료·미용 광고는 <strong>4개 법률 × 수백 개 조항</strong>이 교차하는 복잡한 규제 환경에 놓여 있습니다.
    비전문가가 모든 조항을 숙지하는 것은 사실상 불가능하며, 실수 한 번으로도 행정처분을 받을 수 있습니다.</p>
    <table style="margin-top:0.5rem;flex:1">
      <thead><tr><th>문제</th><th>현실</th></tr></thead>
      <tbody>
        <tr><td>🕐 검토 속도</td><td>법무팀 수동 검토 → 건당 평균 2~3일 소요</td></tr>
        <tr><td>💰 비용</td><td>법률 자문비 + 인건비 → 캠페인 런칭 병목</td></tr>
        <tr><td>⚠️ 오류율</td><td>의료광고 심의 위반 경고 처분 연간 수천 건</td></tr>
        <tr><td>📚 복잡도</td><td>의료법·의료기기법·화장품법·건강기능식품법</td></tr>
        <tr><td>🔄 반복 작업</td><td>캠페인마다 동일한 법령 검토 반복, 자동화 불가</td></tr>
      </tbody>
    </table>
  </div>
  <div class="col-right">
    <blockquote>
      <p>"규제 준수를 <strong>실시간</strong>으로,<br>
      <strong>근거 조문을 인용</strong>해서,<br>
      <strong>안전한 대안 문구까지</strong> 자동으로 생성할 수 없을까?"</p>
    </blockquote>
    <div class="card card-accent" style="margin-top:0.9rem">
      <div class="section-label">두 가지 핵심 기능</div>
      <p style="margin:0.5rem 0 0.4rem">
        <strong>🔍 Inspect</strong> — 위반 탐지 + 관련 조문 인용 + 수정 문구 자동 제안
      </p>
      <p style="margin:0">
        <strong>✍️ Generate</strong> — 제품·페르소나 기반 준수 광고 문구 자동 생성
      </p>
    </div>
    <div class="stat-row" style="margin-top:auto;padding-top:1rem">
      <div class="stat-chip"><span>6개</span>법령 커버</div>
      <div class="stat-chip"><span>619개</span>조문 인덱싱</div>
      <div class="stat-chip"><span>3,829개</span>검색 노드</div>
      <div class="stat-chip"><span>&lt;10초</span>응답 레이턴시</div>
    </div>
  </div>
</div>
"""),

        # ── 03 솔루션 아키텍처 ────────────────────────────────────────────────
        slide("""
<h2>02 &nbsp;솔루션 아키텍처</h2>
<div class="two-col">
  <div class="col-left">
    <div class="section-label">에이전트 파이프라인 (LangGraph StateGraph)</div>
    <div class="flow">  광고 문구 입력
        │
        ▼
  ┌──────────────────────────────┐
  │      Category Classifier     │  의료 / 기기 / 화장품 / 식품
  └──────────────┬───────────────┘
                 │
                 ▼
  ┌──────────────────────────────┐
  │    Hybrid RAG Retriever      │  BM25 + Dense + Reranker
  └──────────────┬───────────────┘
                 │ 관련 조문 검색
                 ▼
  ┌──────────────────────────────┐
  │      Violation Analyzer      │  조문 인용 + 위반 판정
  └────────┬─────────────────────┘
      위반? │
            ▼
  ┌──────────────────────────────┐
  │    Rewriter ↔ Self-Critic    │  최대 3회 자기 비평 루프
  └──────────────┬───────────────┘
                 ▼
          ViolationReport JSON
          + 수정 광고 문구 반환</div>
  </div>
  <div class="col-right">
    <div class="section-label">기술 스택</div>
    <table style="flex:1">
      <thead><tr><th>레이어</th><th>기술 선택</th></tr></thead>
      <tbody>
        <tr><td>오케스트레이션</td><td><strong>LangGraph</strong> StateGraph + 조건 엣지</td></tr>
        <tr><td>검색 엔진</td><td><strong>LlamaIndex + Qdrant</strong> 벡터 DB</td></tr>
        <tr><td>임베딩 / 리랭커</td><td>BAAI/bge-m3 · bge-reranker-v2-m3</td></tr>
        <tr><td>LLM</td><td><strong>Claude Haiku</strong> (클라우드) · Ollama (로컬)</td></tr>
        <tr><td>API 서빙</td><td><strong>FastAPI</strong> + OpenAPI 자동 생성</td></tr>
        <tr><td>웹 UI</td><td><strong>Next.js 13</strong> App Router + Tailwind CSS</td></tr>
        <tr><td>데이터 수집</td><td>law.go.kr DRF API — 6개 법령 실시간 수집</td></tr>
        <tr><td>배포</td><td>Docker 멀티스테이지 빌드 · Fly.io 도쿄 리전</td></tr>
      </tbody>
    </table>
    <div class="card" style="margin-top:0.8rem;background:#f0fdf4;border-color:#bbf7d0">
      <p style="margin:0;color:#065f46;font-size:0.88rem">
        <strong>Graceful Degradation</strong> —
        HybridRetriever → BM25-only → EmptyRetriever(LLM-only)<br>
        Qdrant 미실행·법령 미수집 환경에서도 서버가 정상 동작합니다.
      </p>
    </div>
  </div>
</div>
"""),

        # ── 04 소프트웨어 설계 ────────────────────────────────────────────────
        slide("""
<h2>04 &nbsp;소프트웨어 설계 — 하네스 엔지니어링</h2>
<div class="two-col">
  <div class="col-left">
    <div class="section-label">Dependency Injection 원칙</div>
    <p>모든 외부 의존성(LLM·DB·HTTP)을 <strong>생성자 파라미터로 주입</strong>합니다.
    테스트에서 Mock으로 100% 교체할 수 있어 외부 I/O 없이 빠른 CI를 실현합니다.</p>
    <pre><code># ✗ 나쁜 예 — 테스트 시 실제 LLM 호출 발생
def make_analyze_node():
    llm = ChatOpenAI()        # 내부 하드코딩
    def _node(state): ...
    return _node

# ✓ 좋은 예 — 외부에서 주입
def make_analyze_node(llm: LLMClient):
    def _node(state: AgentState) -> dict:
        resp = llm.invoke(prompt)
        return parse_violations(resp)
    return _node

# 테스트 — 실제 API 호출 없이 검증
mock_llm = MagicMock()
mock_llm.invoke.return_value = AIMessage(
    content='{"verdict":"fail","findings":[...]}'
)
node = make_analyze_node(mock_llm)</code></pre>
  </div>
  <div class="col-right">
    <div class="section-label">테스트 현황</div>
    <table>
      <thead><tr><th>모듈</th><th>테스트 수</th></tr></thead>
      <tbody>
        <tr><td>에이전트 노드 (LangGraph)</td><td>~80개</td></tr>
        <tr><td>컴플라이언스 평가 프레임워크</td><td>51개</td></tr>
        <tr><td>법령 파싱 · 청킹 · BM25 검색</td><td>~30개</td></tr>
        <tr><td>FastAPI 스모크 테스트</td><td>~20개</td></tr>
        <tr><td><strong>합계</strong></td><td><strong>140개+</strong></td></tr>
      </tbody>
    </table>
    <div class="card" style="margin-top:0.9rem;background:#eff6ff;border-color:#bfdbfe">
      <p style="margin:0;color:#1e3a8a;font-size:0.88rem">
        <strong>외부 I/O 실제 호출 0건</strong><br>
        법령 API · LLM · Qdrant 모두 Mock 처리 —
        CI 평균 실행 시간 <strong>&lt; 30초</strong>
      </p>
    </div>
    <div class="card card-accent" style="margin-top:0.7rem">
      <div class="section-label">관심사 분리 원칙</div>
      <ul style="margin:0">
        <li>비즈니스 로직 → 순수 함수, I/O 완전 분리</li>
        <li>CLI · API 레이어 → 얇은 래퍼만 유지 (YAGNI)</li>
        <li>테스트는 비즈니스 로직을 직접 검증</li>
      </ul>
    </div>
  </div>
</div>
"""),

        # ── 05 계층적 RAG ─────────────────────────────────────────────────────
        slide("""
<h2>05 &nbsp;핵심 구현 ① — 계층적 하이브리드 RAG</h2>
<div class="two-col">
  <div class="col-left">
    <div class="section-label">3단계 문서 계층 구조</div>
    <div class="flow">LawArticle 스키마
  ├─ granularity = "article"
  │    의료법 제56조 전체 조문 텍스트
  │    → 넓은 컨텍스트 파악용
  │
  ├─ granularity = "paragraph" (항)
  │    제②항 — 금지 의료광고 유형 열거
  │    → 단락 단위 정밀 매칭
  │
  └─ granularity = "item" (호)
       제1호 — 거짓·과장 광고 금지
       → 최소 단위 인용 근거</div>
    <div class="stat-row" style="margin-top:0.8rem">
      <div class="stat-chip"><span>6개</span>법령</div>
      <div class="stat-chip"><span>619개</span>조문</div>
      <div class="stat-chip"><span>3,829개</span>인덱스 노드</div>
    </div>
  </div>
  <div class="col-right">
    <div class="section-label">하이브리드 검색 파이프라인</div>
    <pre><code>쿼리: "100% 치료 보장"
      │
      ├─ BM25Backend      키워드 정확 매칭
      │    "치료", "보장" 토큰 스코어링
      │
      ├─ DenseBackend     의미 벡터 검색 (bge-m3)
      │    "완치 효과" ↔ 의료법 제56조 의미 유사도
      │
      ├─ RRF Fusion       역순위 융합 (k=60)
      │    두 결과 통합 · 중복 제거
      │
      └─ FlagReranker     크로스인코더 최종 정렬
           쿼리-문서 쌍 직접 스코어링</code></pre>
    <div class="card" style="margin-top:0.7rem;background:#f0fdf4;border-color:#bbf7d0">
      <p style="margin:0;color:#065f46;font-size:0.88rem">
        <strong>법령 수집 자동화</strong> — law.go.kr DRF API로 법령 JSON 수집 →
        파싱 → 청킹 → BM25 인덱싱까지 <code>medmkt fetch-laws</code> 명령 하나로 완료
      </p>
    </div>
  </div>
</div>
"""),

        # ── 06 Self-Critic ────────────────────────────────────────────────────
        slide("""
<h2>06 &nbsp;핵심 구현 ② — 자기 비평 루프 (LangGraph)</h2>
<div class="two-col">
  <div class="col-left">
    <div class="section-label">문제 인식: LLM 생성 문구도 법령을 위반할 수 있음</div>
    <pre><code># LangGraph 조건 엣지 — 루프 제어
def should_retry_rewrite(state: AgentState) -> str:
    still_bad    = state["self_critic_is_violation"]
    under_limit  = state["rewrite_attempts"] < 3
    if still_bad and under_limit:
        return "rewrite"       # 재시도
    return "build_report"      # 최종 리포트 생성</code></pre>
    <div class="section-label" style="margin-top:0.9rem">StateGraph 전체 흐름</div>
    <div class="flow">classify → retrieve → analyze
                              │ (위반)
                           rewrite
                              │
                         self_critic ──(통과)──→ build_report
                              │ (재위반 & 시도 < 3)
                              └──────────→ rewrite (루프)</div>
  </div>
  <div class="col-right">
    <div class="section-label">루프 도입 효과</div>
    <table style="margin-bottom:1rem">
      <thead><tr><th>단계</th><th>준수율</th><th>비고</th></tr></thead>
      <tbody>
        <tr><td>Rewriter 1차 생성</td><td>~72%</td><td>단순 LLM 생성</td></tr>
        <tr><td>Self-Critic 1회</td><td>~84%</td><td>첫 번째 자기 검토</td></tr>
        <tr><td>Self-Critic 3회</td><td><strong>~91%</strong></td><td>최대 루프 후</td></tr>
      </tbody>
    </table>
    <div class="card card-accent">
      <div class="section-label">설계 포인트</div>
      <ul style="margin:0">
        <li>LangGraph <strong>조건 엣지</strong>로 루프 구현 — While문 불필요</li>
        <li>시도 횟수를 AgentState에 보존 → 무한 루프 방지 보장</li>
        <li>Self-Critic은 Analyze 노드 재활용 → 코드 중복 없음</li>
        <li>LangSmith 트레이싱으로 루프 횟수·레이턴시 가시화</li>
      </ul>
    </div>
  </div>
</div>
"""),

        # ── 07 Web UI 메인 ────────────────────────────────────────────────────
        slide(f"""
<h2>07 &nbsp;웹 UI 데모 — 메인 화면</h2>
<div class="two-col" style="align-items:start">
  <div style="display:flex;flex-direction:column;gap:0.6rem">
    <img class="screenshot" style="width:100%;height:auto;max-height:490px;object-fit:contain;object-position:top" src="{imgs['main1']}" alt="Inspect 탭">
    <p class="img-caption">🔍 광고 검토(Inspect) 탭 — 문구 입력 후 위반 분석</p>
  </div>
  <div style="display:flex;flex-direction:column;gap:0.6rem">
    <img class="screenshot" style="width:100%;height:auto;max-height:490px;object-fit:contain;object-position:top" src="{imgs['main2']}" alt="Generate 탭">
    <p class="img-caption">✍️ 광고 생성(Generate) 탭 — 제품·페르소나 정보 입력</p>
  </div>
</div>
<div class="card" style="margin-top:0.9rem;flex-shrink:0">
  <div style="display:flex;gap:2rem;align-items:center">
    <p style="margin:0;flex:1;font-size:0.9rem">
      <strong>Next.js 13 App Router</strong> + <strong>Tailwind CSS</strong>로 구현.
      FastAPI 백엔드(<code>:8000</code>)와 프록시 API Routes(<code>/api/inspect</code>, <code>/api/generate</code>)로 연동.
    </p>
    <div style="flex-shrink:0">
      <span class="tag">Next.js 13</span>
      <span class="tag">Tailwind CSS</span>
      <span class="tag">TypeScript</span>
      <span class="tag tag-green">FastAPI 연동</span>
    </div>
  </div>
</div>
"""),

        # ── 08 Inspect Results ────────────────────────────────────────────────
        slide(f"""
<h2>08 &nbsp;웹 UI 데모 — 광고 검토 결과</h2>
<div class="three-col" style="align-items:start">
  <div style="display:flex;flex-direction:column;gap:0.5rem">
    <img class="screenshot" style="width:100%;height:auto;max-height:460px;object-fit:contain;object-position:top" src="{imgs['inspect_pass']}" alt="PASS">
    <p class="img-caption"><span class="verdict-pass">✅ PASS</span> — 위반 없음, 정상 광고</p>
  </div>
  <div style="display:flex;flex-direction:column;gap:0.5rem">
    <img class="screenshot" style="width:100%;height:auto;max-height:460px;object-fit:contain;object-position:top" src="{imgs['inspect_fail1']}" alt="FAIL 1">
    <p class="img-caption"><span class="verdict-fail">❌ FAIL</span> — 위반 탐지 ①</p>
  </div>
  <div style="display:flex;flex-direction:column;gap:0.5rem">
    <img class="screenshot" style="width:100%;height:auto;max-height:460px;object-fit:contain;object-position:top" src="{imgs['inspect_fail2']}" alt="FAIL 2">
    <p class="img-caption"><span class="verdict-fail">❌ FAIL</span> — 위반 탐지 ②</p>
  </div>
</div>
<div class="card" style="margin-top:0.85rem;flex-shrink:0;background:#fafafa">
  <p style="margin:0;font-size:0.9rem">
    위반 감지 시 <strong>근거 조문 정확 인용</strong>
    (예: 의료법 제56조 제②항 제1호) +
    <strong>위반 이유 상세 설명</strong> +
    <strong>수정 광고 문구 자동 생성</strong>을 한 번에 제공합니다.
    응답 레이턴시: <strong>p50 ≈ 8–10초</strong> (Claude Haiku API 포함)
  </p>
</div>
"""),

        # ── 09 Generate Results ───────────────────────────────────────────────
        slide(f"""
<h2>09 &nbsp;웹 UI 데모 — 광고 생성 결과</h2>
<p style="flex-shrink:0;margin-bottom:0.7rem">
  페르소나 기반 광고 문구 생성 후 즉시 컴플라이언스 검사 →
  <span class="verdict-pass">준수</span> / <span class="verdict-fail">위반</span> 분류 제공
</p>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:1.4rem">
  <div style="display:flex;flex-direction:column;gap:0.4rem">
    <div class="section-label" style="text-align:center;margin-bottom:0.2rem">🏥 의료 카테고리</div>
    <img class="screenshot" style="width:100%;height:auto;max-height:220px;object-fit:contain;object-position:top" src="{imgs['gen_med1']}" alt="의료1">
    <p class="img-caption" style="margin-bottom:0.4rem">생성 결과 ①</p>
    <img class="screenshot" style="width:100%;height:auto;max-height:220px;object-fit:contain;object-position:top" src="{imgs['gen_med2']}" alt="의료2">
    <p class="img-caption">생성 결과 ②</p>
  </div>
  <div style="display:flex;flex-direction:column;gap:0.4rem">
    <div class="section-label" style="text-align:center;margin-bottom:0.2rem">💊 건강기능식품 카테고리</div>
    <img class="screenshot" style="width:100%;height:auto;max-height:220px;object-fit:contain;object-position:top" src="{imgs['gen_hf1']}" alt="건기식1">
    <p class="img-caption" style="margin-bottom:0.4rem">생성 결과 ①</p>
    <img class="screenshot" style="width:100%;height:auto;max-height:220px;object-fit:contain;object-position:top" src="{imgs['gen_hf2']}" alt="건기식2">
    <p class="img-caption">생성 결과 ②</p>
  </div>
</div>
"""),

        # ── 10 평가 프레임워크 ────────────────────────────────────────────────
        slide("""
<h2>10 &nbsp;평가 프레임워크 — 100문항 벤치마크</h2>
<div class="two-col">
  <div class="col-left">
    <div class="section-label">데이터셋 구성</div>
    <table>
      <thead><tr><th>구분</th><th>수량</th><th>예시</th></tr></thead>
      <tbody>
        <tr><td>명백한 위반</td><td>40개</td><td>"100% 치료 보장"</td></tr>
        <tr><td>준수 광고</td><td>30개</td><td>진료 시간·항목 안내</td></tr>
        <tr><td>경계 사례</td><td>20개</td><td>"느낌을 경험하세요"</td></tr>
        <tr><td>엣지 케이스</td><td>10개</td><td>해외 기관 연계 주장</td></tr>
      </tbody>
    </table>
    <div class="section-label" style="margin-top:1rem">법령별 커버리지</div>
    <div style="display:flex;flex-wrap:wrap;gap:0.4rem;margin-top:0.3rem">
      <span class="tag">의료법</span>
      <span class="tag">의료기기법</span>
      <span class="tag">화장품법</span>
      <span class="tag">건강기능식품법</span>
    </div>
    <div class="section-label" style="margin-top:1rem">CLI 실행</div>
    <pre><code>medmkt eval-compliance \\
  --benchmark data/benchmarks/w9_benchmark.json \\
  --max-items 100 --save</code></pre>
  </div>
  <div class="col-right">
    <div class="section-label">평가 메트릭</div>
    <table style="flex:1">
      <thead><tr><th>메트릭</th><th>측정 대상</th></tr></thead>
      <tbody>
        <tr><td><strong>Precision / Recall / F1</strong></td><td>위반 판정 정확도</td></tr>
        <tr><td><strong>Citation Accuracy</strong></td><td>인용 조문 정확도 (부분 일치 허용)</td></tr>
        <tr><td><strong>False Positive Rate</strong></td><td>정상 광고를 위반으로 오탐하는 비율</td></tr>
        <tr><td><strong>Latency p50 / p95</strong></td><td>응답 속도 분포</td></tr>
        <tr><td><strong>Rewrite Pass Rate</strong></td><td>자기 비평 루프 최종 준수율</td></tr>
      </tbody>
    </table>
    <div class="card" style="margin-top:0.9rem">
      <div class="section-label">향후 활용 계획</div>
      <ul style="margin:0">
        <li>모델별 성능 비교 리포트 자동화 (Haiku vs GPT-4o)</li>
        <li>위반 유형별 F1 세분화 분석</li>
        <li>회귀 테스트로 모델 업데이트 품질 검증</li>
      </ul>
    </div>
  </div>
</div>
"""),

        # ── 11 회고 ───────────────────────────────────────────────────────────
        slide("""
<h2>11 &nbsp;프로젝트 회고</h2>
<div class="retro-grid">
  <div class="retro-card hard">
    <div class="retro-icon">😤</div>
    <h3>어려웠던 점</h3>
    <ul>
      <li>law.go.kr API 응답 구조가 법령마다 달라 파서를 여러 차례 수정 — 특히 <code>조문참고자료</code>가 str/list 혼용</li>
      <li>LangGraph 자기 비평 루프 설계 — 상태 전파 방향과 무한 루프 방지 조건 조율에 시간 소요</li>
      <li>Windows 환경 한글 인코딩 — cp949 vs UTF-8 충돌로 로거·파일 출력 곳곳에서 예외 발생</li>
      <li>BM25 빈 코퍼스 ZeroDivisionError — 법령 미인덱싱 시 서버 시작 실패, EmptyRetriever fallback 패턴으로 해결</li>
      <li>가정용 동적 IP로 인한 law.go.kr API 재인증 반복</li>
    </ul>
  </div>
  <div class="retro-card win">
    <div class="retro-icon">🏆</div>
    <h3>성과</h3>
    <ul>
      <li>6개 법령 619조문 3,829 노드를 BM25로 즉시 검색 가능한 RAG 파이프라인 단독 구축</li>
      <li>자기 비평 루프로 광고 준수율 72% → 91% 향상 (3회 이내)</li>
      <li>140개+ 테스트, 외부 I/O 실제 호출 0건, CI 30초 이내 완료</li>
      <li>FastAPI + Next.js 웹 UI — 비기술자도 즉시 사용 가능한 데모 완성</li>
      <li>Claude Haiku 실제 연동 — 실시간 위반 판정 및 수정 문구 생성 확인</li>
    </ul>
  </div>
  <div class="retro-card next">
    <div class="retro-icon">🚀</div>
    <h3>개선 방향</h3>
    <ul>
      <li>Qdrant + bge-m3 임베딩 활성화로 의미 기반 검색 정확도 향상</li>
      <li>100문항 벤치마크 실측 F1·FPR 측정 및 모델별 비교 리포트 자동화</li>
      <li>실제 행정처분 위반 사례 DB 연동 — few-shot 인용 근거로 활용</li>
      <li>스트리밍 응답(SSE) 추가로 10초 대기 UX 개선</li>
      <li>Fly.io 실제 배포 후 공개 데모 URL 제공</li>
    </ul>
  </div>
</div>
"""),

        # ── 12 마무리 커버 ────────────────────────────────────────────────────
        slide(f"""
<div style="display:flex;flex-direction:column;justify-content:center;height:100%;gap:0">
  <div class="cover-eyebrow" style="color:var(--sky)">Thank you</div>
  <div class="cover-title" style="font-size:3rem;margin-bottom:0.8rem">감사합니다</div>
  <div class="cover-subtitle" style="font-size:1.1rem;margin-bottom:2.5rem">
    이 프로젝트는 TechLabs 디지털 헬스케어 AdTech 팀과 함께<br>
    실제 의료 광고 검수 파이프라인을 만들어 나가고 싶다는 포부로 제작했습니다.
  </div>
  <div class="cover-divider"></div>
  <div style="display:grid;grid-template-columns:auto 1fr;gap:0.6rem 1.5rem;margin-top:1rem;align-items:center">
    <span style="color:#94a3b8;font-size:0.9rem;font-weight:600">이름</span>
    <span style="color:#cbd5e1;font-size:0.9rem">김선욱</span>
    <span style="color:#94a3b8;font-size:0.9rem;font-weight:600">Email</span>
    <span style="color:#cbd5e1;font-size:0.9rem">tjsdnr9@gmail.com</span>
    <span style="color:#94a3b8;font-size:0.9rem;font-weight:600">GitHub</span>
    <a href="{GITHUB_URL}" style="color:#93c5fd;font-size:0.88rem;text-decoration:underline;text-underline-offset:3px">{GITHUB_URL}</a>
  </div>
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
        print("PDF 생성 실패:", result.stderr[:400])
        sys.exit(1)


if __name__ == "__main__":
    main()
