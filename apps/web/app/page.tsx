'use client';

import { useState } from 'react';
import InspectPanel from './components/InspectPanel';
import GeneratePanel from './components/GeneratePanel';

type Tab = 'inspect' | 'generate';

const TABS: { id: Tab; label: string; description: string }[] = [
  { id: 'inspect', label: '광고 검토', description: '기존 광고 문구의 의료법 준수 여부를 검사합니다' },
  { id: 'generate', label: '광고 생성', description: '페르소나 기반으로 규정 준수 광고 카피를 생성합니다' },
];

export default function Home() {
  const [activeTab, setActiveTab] = useState<Tab>('inspect');
  const active = TABS.find((t) => t.id === activeTab)!;

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-10">
        <div className="max-w-3xl mx-auto px-6 h-14 flex items-center gap-3">
          <div className="w-7 h-7 rounded-lg bg-blue-600 flex items-center justify-center flex-shrink-0">
            <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
          </div>
          <div>
            <span className="text-sm font-bold text-slate-800">의료 광고 AI 어시스턴트</span>
            <span className="ml-2 text-xs text-slate-400 hidden sm:inline">Medical Marketing Compliance Agent</span>
          </div>
        </div>
      </header>

      <div className="max-w-3xl mx-auto px-6 py-8 space-y-6">
        {/* Tab bar */}
        <div className="bg-white rounded-xl border border-slate-200 p-1 flex gap-1 shadow-sm">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex-1 py-2 px-4 text-sm font-medium rounded-lg transition-colors ${
                activeTab === tab.id
                  ? 'bg-blue-600 text-white shadow-sm'
                  : 'text-slate-600 hover:text-slate-800 hover:bg-slate-50'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Description */}
        <p className="text-sm text-slate-500">{active.description}</p>

        {/* Panel */}
        {activeTab === 'inspect' ? <InspectPanel /> : <GeneratePanel />}
      </div>

      {/* Footer */}
      <footer className="max-w-3xl mx-auto px-6 py-8 text-center">
        <p className="text-xs text-slate-400">
          LangGraph · LlamaIndex · FastAPI · Next.js &mdash; 포트폴리오 프로젝트
        </p>
      </footer>
    </div>
  );
}
