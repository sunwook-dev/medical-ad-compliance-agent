'use client';

import { useState } from 'react';

const CATEGORIES = [
  { value: 'medical', label: '의료 (병원 · 의사)' },
  { value: 'medical_device', label: '의료기기' },
  { value: 'cosmetic', label: '화장품' },
  { value: 'health_food', label: '건강기능식품' },
];

const TONES = ['친근한', '전문적인', '감성적인', '신뢰감있는'] as const;
type Tone = (typeof TONES)[number];

interface Variant {
  headline: string;
  body: string;
  cta: string;
  tone?: string;
}

interface GenerativeReport {
  product_name: string;
  product_category: string;
  total_generated: number;
  compliant_variants: Variant[];
  violating_variants: Variant[];
  latency_ms: number;
}

interface FormState {
  productName: string;
  category: string;
  benefits: string;
  personaName: string;
  ageRange: string;
  concerns: string;
  tone: Tone;
  numVariants: number;
}

const DEFAULT_FORM: FormState = {
  productName: '',
  category: 'medical',
  benefits: '',
  personaName: '일반 소비자',
  ageRange: '30-40',
  concerns: '',
  tone: '친근한',
  numVariants: 3,
};

export default function GeneratePanel() {
  const [form, setForm] = useState<FormState>(DEFAULT_FORM);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<GenerativeReport | null>(null);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.productName.trim()) return;

    setLoading(true);
    setError(null);
    setReport(null);

    const payload = {
      product_name: form.productName.trim(),
      product_category: form.category,
      key_benefits: form.benefits
        .split(',')
        .map((b) => b.trim())
        .filter(Boolean),
      persona: {
        name: form.personaName.trim(),
        age_range: form.ageRange.trim(),
        concerns: form.concerns
          .split(',')
          .map((c) => c.trim())
          .filter(Boolean),
        tone: form.tone,
      },
      num_variants: form.numVariants,
    };

    try {
      const res = await fetch('/api/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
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

  return (
    <div className="space-y-4">
      {/* Form card */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6">
        <form onSubmit={handleSubmit} className="space-y-5">
          {/* Product */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5 uppercase tracking-wide">
                제품명
              </label>
              <input
                type="text"
                value={form.productName}
                onChange={(e) => set('productName', e.target.value)}
                placeholder="예: 스마일라식"
                className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 transition"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5 uppercase tracking-wide">
                카테고리
              </label>
              <select
                value={form.category}
                onChange={(e) => set('category', e.target.value)}
                className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 transition"
              >
                {CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>{c.label}</option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5 uppercase tracking-wide">
              핵심 혜택 <span className="font-normal normal-case text-slate-400">(쉼표 구분)</span>
            </label>
            <input
              type="text"
              value={form.benefits}
              onChange={(e) => set('benefits', e.target.value)}
              placeholder="예: 빠른 회복, 흉터 최소화, 정밀 기술"
              className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 transition"
            />
          </div>

          {/* Persona section */}
          <div className="border-t border-slate-100 pt-4">
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-3">페르소나</p>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1.5">이름</label>
                <input
                  type="text"
                  value={form.personaName}
                  onChange={(e) => set('personaName', e.target.value)}
                  className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 transition"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1.5">연령대</label>
                <input
                  type="text"
                  value={form.ageRange}
                  onChange={(e) => set('ageRange', e.target.value)}
                  placeholder="예: 30-40"
                  className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 transition"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1.5">
                  관심사 <span className="text-slate-400 font-normal">(쉼표 구분)</span>
                </label>
                <input
                  type="text"
                  value={form.concerns}
                  onChange={(e) => set('concerns', e.target.value)}
                  placeholder="예: 안전성, 비용, 회복 기간"
                  className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 transition"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1.5">광고 톤</label>
                <div className="grid grid-cols-2 gap-1.5">
                  {TONES.map((t) => (
                    <label
                      key={t}
                      className={`flex items-center justify-center px-2 py-1.5 rounded-lg border text-xs font-medium cursor-pointer transition ${
                        form.tone === t
                          ? 'border-blue-500 bg-blue-50 text-blue-700'
                          : 'border-slate-200 text-slate-600 hover:border-slate-300'
                      }`}
                    >
                      <input
                        type="radio"
                        name="tone"
                        value={t}
                        checked={form.tone === t}
                        onChange={() => set('tone', t)}
                        className="sr-only"
                      />
                      {t}
                    </label>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Variants slider */}
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5 uppercase tracking-wide">
              변형 수: <span className="text-blue-600">{form.numVariants}개</span>
            </label>
            <input
              type="range"
              min={1}
              max={5}
              value={form.numVariants}
              onChange={(e) => set('numVariants', Number(e.target.value))}
              className="w-full accent-blue-600"
            />
            <div className="flex justify-between text-xs text-slate-400 mt-0.5">
              <span>1</span><span>5</span>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading || !form.productName.trim()}
            className="w-full py-2.5 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 disabled:cursor-not-allowed rounded-lg transition"
          >
            {loading ? (
              <span className="flex items-center justify-center gap-2">
                <svg className="animate-spin h-4 w-4" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                생성 중…
              </span>
            ) : '광고 생성하기'}
          </button>
        </form>
      </div>

      {/* Error */}
      {error && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-4 text-sm text-red-700">
          <strong>오류:</strong> {error}
        </div>
      )}

      {/* Results */}
      {report && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <p className="text-sm text-slate-600">
              <span className="font-semibold text-green-600">{report.compliant_variants.length}개 통과</span>
              {report.violating_variants.length > 0 && (
                <span className="text-red-400 ml-2">/ {report.violating_variants.length}개 위반</span>
              )}
              <span className="text-slate-400 ml-2">— 총 {report.total_generated}개 생성</span>
            </p>
            <span className="text-xs text-slate-400">{report.latency_ms.toLocaleString()}ms</span>
          </div>

          {/* Compliant variants */}
          {report.compliant_variants.map((v, i) => (
            <div key={i} className="bg-white rounded-xl border border-green-200 shadow-sm p-5">
              <div className="flex items-center gap-2 mb-3">
                <span className="text-xs font-bold text-green-700 bg-green-100 px-2 py-0.5 rounded-full">
                  PASS {i + 1}
                </span>
                {v.tone && <span className="text-xs text-slate-400">{v.tone}</span>}
              </div>
              <h3 className="text-base font-bold text-slate-800 mb-2">{v.headline}</h3>
              <p className="text-sm text-slate-600 leading-relaxed mb-3">{v.body}</p>
              <p className="text-xs font-semibold text-blue-600">→ {v.cta}</p>
            </div>
          ))}

          {/* Violating variants */}
          {report.violating_variants.length > 0 && (
            <>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide pt-1">
                위반 의심 — 사용 주의
              </p>
              {report.violating_variants.map((v, i) => (
                <div key={i} className="bg-slate-50 rounded-xl border border-slate-200 p-5 opacity-50">
                  <h3 className="text-sm font-bold text-slate-500 line-through mb-1">{v.headline}</h3>
                  <p className="text-xs text-slate-400">{v.body}</p>
                </div>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}
