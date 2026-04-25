'use client';

import { useState } from 'react';

type Severity = 'high' | 'medium' | 'low';
type Verdict = 'pass' | 'warn' | 'fail';

interface Finding {
  article_citation: string;
  span: string;
  rationale: string;
  severity: Severity;
  suggested_fix?: string | null;
}

interface ViolationReport {
  overall_verdict: Verdict;
  findings: Finding[];
  rewritten_copy?: string | null;
  rewrite_attempts?: number | null;
  latency_ms: number;
}

const CATEGORIES = [
  { value: '', label: '카테고리 자동 감지' },
  { value: 'medical', label: '의료 (병원 · 의사)' },
  { value: 'medical_device', label: '의료기기' },
  { value: 'cosmetic', label: '화장품' },
  { value: 'health_food', label: '건강기능식품' },
];

const SEVERITY_STYLE: Record<Severity, { border: string; bg: string; badge: string; label: string }> = {
  high: {
    border: 'border-l-red-400',
    bg: 'bg-red-50',
    badge: 'bg-red-100 text-red-700',
    label: 'HIGH',
  },
  medium: {
    border: 'border-l-yellow-400',
    bg: 'bg-yellow-50',
    badge: 'bg-yellow-100 text-yellow-700',
    label: 'MED',
  },
  low: {
    border: 'border-l-sky-400',
    bg: 'bg-sky-50',
    badge: 'bg-sky-100 text-sky-700',
    label: 'LOW',
  },
};

const VERDICT_CONFIG: Record<Verdict, { pill: string; icon: string; label: string }> = {
  pass: { pill: 'bg-green-100 text-green-800 ring-green-200', icon: '✓', label: 'PASS — 위반 없음' },
  warn: { pill: 'bg-yellow-100 text-yellow-800 ring-yellow-200', icon: '⚠', label: 'WARN — 주의 필요' },
  fail: { pill: 'bg-red-100 text-red-800 ring-red-200', icon: '✗', label: 'FAIL — 위반 감지' },
};

const EXAMPLES = [
  '우리 병원 암 치료 성공률 98%! 반드시 낫습니다. 안 나으면 전액 환불.',
  '강남 최고 성형외과! 어디를 가도 우리만큼 잘 하는 곳은 없습니다.',
  '안과 검진 프로그램: 시력·안압·안저 검사 포함. 결과는 전문의가 설명해드립니다.',
];

export default function InspectPanel() {
  const [copy, setCopy] = useState('');
  const [category, setCategory] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<ViolationReport | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = copy.trim();
    if (!trimmed) return;

    setLoading(true);
    setError(null);
    setReport(null);

    try {
      const res = await fetch('/api/inspect', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ copy: trimmed, product_category: category || null }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail ?? `오류 ${res.status}`);
      }
      setReport(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : '알 수 없는 오류가 발생했습니다.');
    } finally {
      setLoading(false);
    }
  };

  const verdict = report ? VERDICT_CONFIG[report.overall_verdict] : null;

  return (
    <div className="space-y-4">
      {/* Input card */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5 uppercase tracking-wide">
              광고 문구
            </label>
            <textarea
              value={copy}
              onChange={(e) => setCopy(e.target.value)}
              rows={4}
              placeholder="검토할 광고 문구를 입력하세요…"
              className="w-full px-3.5 py-2.5 text-sm text-slate-800 border border-slate-300 rounded-lg resize-none placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition"
              required
            />
            {/* Quick examples */}
            <div className="mt-2 flex flex-wrap gap-1.5">
              {EXAMPLES.map((ex, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => setCopy(ex)}
                  className="text-xs text-blue-600 bg-blue-50 hover:bg-blue-100 px-2 py-0.5 rounded-full transition truncate max-w-[180px]"
                >
                  예시 {i + 1}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5 uppercase tracking-wide">
              제품 카테고리
            </label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition"
            >
              {CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>{c.label}</option>
              ))}
            </select>
          </div>

          <button
            type="submit"
            disabled={loading || !copy.trim()}
            className="w-full py-2.5 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 disabled:cursor-not-allowed rounded-lg transition"
          >
            {loading ? (
              <span className="flex items-center justify-center gap-2">
                <svg className="animate-spin h-4 w-4" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                검토 중…
              </span>
            ) : '광고 검토하기'}
          </button>
        </form>
      </div>

      {/* Error */}
      {error && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-4 text-sm text-red-700">
          <strong>오류:</strong> {error}
        </div>
      )}

      {/* Result card */}
      {report && verdict && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-5">
          {/* Verdict */}
          <div className="flex items-center justify-between">
            <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-sm font-bold ring-1 ${verdict.pill}`}>
              {verdict.icon} {verdict.label}
            </span>
            <span className="text-xs text-slate-400">{report.latency_ms.toLocaleString()}ms</span>
          </div>

          {/* Findings */}
          {report.findings.length > 0 && (
            <div>
              <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-3">
                위반 항목 {report.findings.length}건
              </h3>
              <ul className="space-y-2.5">
                {report.findings.map((f, i) => {
                  const sev = SEVERITY_STYLE[f.severity] ?? SEVERITY_STYLE.low;
                  return (
                    <li key={i} className={`border-l-4 pl-4 py-3 rounded-r-lg ${sev.border} ${sev.bg}`}>
                      <div className="flex items-center gap-2 mb-1.5">
                        <span className={`text-xs font-bold px-1.5 py-0.5 rounded ${sev.badge}`}>
                          {sev.label}
                        </span>
                        <span className="text-xs font-semibold text-slate-700">{f.article_citation}</span>
                      </div>
                      {f.span && (
                        <p className="text-xs text-slate-500 italic mb-1">&ldquo;{f.span}&rdquo;</p>
                      )}
                      <p className="text-sm text-slate-700">{f.rationale}</p>
                      {f.suggested_fix && (
                        <p className="text-xs text-slate-500 mt-1.5">
                          💡 <span className="font-medium">제안:</span> {f.suggested_fix}
                        </p>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}

          {report.findings.length === 0 && (
            <p className="text-sm text-slate-500">위반 항목이 발견되지 않았습니다.</p>
          )}

          {/* Rewritten copy */}
          {report.rewritten_copy && (
            <div className="bg-green-50 border border-green-200 rounded-lg p-4">
              <h3 className="text-xs font-semibold text-green-700 uppercase tracking-wide mb-2">
                수정된 문구{report.rewrite_attempts != null ? ` (${report.rewrite_attempts}회 수정)` : ''}
              </h3>
              <p className="text-sm text-green-900 leading-relaxed">{report.rewritten_copy}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
