import React from 'react'
import { Toaster } from 'react-hot-toast'
import { ChevronRight, Stethoscope } from 'lucide-react'
import clsx from 'clsx'
import { AppProvider, useApp } from '@/contexts/AppContext'
import Sidebar from '@/components/Sidebar'
import ChatInterface from '@/components/ChatInterface'
import DocumentUpload from '@/components/DocumentUpload'
import FineTuningPanel from '@/components/FineTuningPanel'
import SettingsPanel from '@/components/SettingsPanel'

function AppContent() {
  const { state, dispatch } = useApp()

  const renderPanel = () => {
    switch (state.activeTab) {
      case 'chat': return <ChatInterface />
      case 'documents': return (
        <div className="flex flex-col h-full">
          <div className="px-4 py-2.5 bg-white dark:bg-gray-900 border-b border-gray-200 dark:border-gray-700">
            <h1 className="text-sm font-semibold text-gray-800 dark:text-gray-100">Documents</h1>
            <p className="text-xs text-gray-400 mt-0.5">Upload PDFs or images for OCR & analysis</p>
          </div>
          <div className="flex-1 overflow-hidden">
            <DocumentUpload />
          </div>
        </div>
      )
      case 'fine-tune': return (
        <div className="flex flex-col h-full">
          <div className="px-4 py-2.5 bg-white dark:bg-gray-900 border-b border-gray-200 dark:border-gray-700">
            <h1 className="text-sm font-semibold text-gray-800 dark:text-gray-100">Fine-Tuning</h1>
            <p className="text-xs text-gray-400 mt-0.5">Train Llama/DeepSeek on your EHR data</p>
          </div>
          <div className="flex-1 overflow-hidden">
            <FineTuningPanel />
          </div>
        </div>
      )
      case 'settings': return <SettingsPanel />
      default: return null
    }
  }

  return (
    <div className="flex h-screen w-screen bg-gray-100 dark:bg-gray-950 overflow-hidden">
      {/* Sidebar */}
      <Sidebar />

      {/* Collapsed sidebar toggle */}
      {!state.isSidebarOpen && (
        <button
          onClick={() => dispatch({ type: 'TOGGLE_SIDEBAR' })}
          className="absolute left-0 top-1/2 -translate-y-1/2 z-50 w-5 h-10 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-r-lg flex items-center justify-center text-gray-400 hover:text-brand-500 shadow-sm"
        >
          <ChevronRight size={12} />
        </button>
      )}

      {/* Main content */}
      <main className="flex-1 flex overflow-hidden rounded-l-2xl shadow-2xl">
        {renderPanel()}
      </main>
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
          style: {
            borderRadius: '12px',
            padding: '10px 14px',
          },
          success: { duration: 3000 },
          error: { duration: 5000 },
        }}
      />
    </AppProvider>
  )
}
