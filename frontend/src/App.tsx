import React from 'react'
import { Toaster } from 'react-hot-toast'
import { AppProvider, useApp } from '@/contexts/AppContext'
import ErrorBoundary from '@/components/ErrorBoundary'
import Sidebar from '@/components/Sidebar'
import Dashboard from '@/components/Dashboard'
import ChatInterface from '@/components/ChatInterface'
import DocumentUpload from '@/components/DocumentUpload'
import FineTuningPanel from '@/components/FineTuningPanel'
import SettingsPanel from '@/components/SettingsPanel'

// ── Panel header shared by Documents / Fine-Tune / Settings ───────────────────
function PanelHeader({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <div className="flex-shrink-0 px-5 py-3 bg-white dark:bg-gray-900 border-b border-gray-200 dark:border-gray-700">
      <h1 className="text-sm font-semibold text-gray-800 dark:text-gray-100">{title}</h1>
      <p className="text-xs text-gray-400 mt-0.5">{subtitle}</p>
    </div>
  )
}

// ── Left panel content (switches per tab) ─────────────────────────────────────
function LeftPanel() {
  const { state } = useApp()

  switch (state.activeTab) {
    case 'home':
      return <Dashboard />

    case 'documents':
      return (
        <div className="flex flex-col h-full">
          <PanelHeader title="Documents" subtitle="Upload PDFs, DOCX files, or medical images for OCR & analysis" />
          <div className="flex-1 overflow-hidden">
            <DocumentUpload />
          </div>
        </div>
      )

    case 'fine-tune':
      return (
        <div className="flex flex-col h-full">
          <PanelHeader title="Fine-Tuning" subtitle="Train Llama or DeepSeek on your own EHR documents" />
          <div className="flex-1 overflow-hidden">
            <FineTuningPanel />
          </div>
        </div>
      )

    case 'settings':
      return <SettingsPanel />

    default:
      return <Dashboard />
  }
}

// ── Root layout ───────────────────────────────────────────────────────────────
function AppContent() {
  return (
    <div className="flex h-screen w-screen overflow-hidden bg-gray-100 dark:bg-gray-950">
      {/* Navigation sidebar */}
      <ErrorBoundary label="Navigation">
        <Sidebar />
      </ErrorBoundary>

      {/* Left content panel */}
      <div className="flex-1 flex flex-col overflow-hidden bg-white dark:bg-gray-900 border-r border-gray-200 dark:border-gray-700 min-w-0">
        <ErrorBoundary label="Content panel">
          <LeftPanel />
        </ErrorBoundary>
      </div>

      {/* Right chat panel — always visible */}
      <div className="w-[380px] flex-shrink-0 flex flex-col bg-white dark:bg-gray-900 border-l border-gray-200 dark:border-gray-700">
        <ErrorBoundary label="Chat">
          <ChatInterface />
        </ErrorBoundary>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <AppProvider>
      <AppContent />
      <Toaster
        position="top-right"
        toastOptions={{
          className: 'text-sm',
          style: { borderRadius: '12px', padding: '10px 14px' },
          success: { duration: 3000 },
          error: { duration: 5000 },
        }}
      />
    </AppProvider>
  )
}
