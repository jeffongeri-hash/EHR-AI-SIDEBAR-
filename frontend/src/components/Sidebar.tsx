import React from 'react'
import {
  MessageSquare,
  FileText,
  Zap,
  Settings,
  ChevronLeft,
  ChevronRight,
  Stethoscope,
} from 'lucide-react'
import clsx from 'clsx'
import { useApp } from '@/contexts/AppContext'
import type { Tab } from '@/types'

const TABS: { id: Tab; label: string; icon: React.ReactNode }[] = [
  { id: 'chat', label: 'Chat', icon: <MessageSquare size={18} /> },
  { id: 'documents', label: 'Documents', icon: <FileText size={18} /> },
  { id: 'fine-tune', label: 'Fine-Tune', icon: <Zap size={18} /> },
  { id: 'settings', label: 'Settings', icon: <Settings size={18} /> },
]

export default function Sidebar() {
  const { state, dispatch } = useApp()

  return (
    <div
      className={clsx(
        'flex flex-col border-r border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 transition-all duration-300',
        state.isSidebarOpen ? 'w-14' : 'w-0 overflow-hidden'
      )}
    >
      {/* Logo */}
      <div className="flex items-center justify-center h-14 border-b border-gray-100 dark:border-gray-800">
        <div className="w-8 h-8 bg-brand-500 rounded-xl flex items-center justify-center">
          <Stethoscope size={16} className="text-white" />
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 flex flex-col items-center gap-1 py-2">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            onClick={() => dispatch({ type: 'SET_TAB', payload: tab.id })}
            title={tab.label}
            className={clsx(
              'w-10 h-10 rounded-xl flex items-center justify-center transition-all',
              state.activeTab === tab.id
                ? 'bg-brand-500 text-white shadow-sm shadow-brand-200 dark:shadow-brand-900'
                : 'text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-800'
            )}
          >
            {tab.icon}
          </button>
        ))}
      </nav>

      {/* Collapse button */}
      <div className="flex justify-center pb-3">
        <button
          onClick={() => dispatch({ type: 'TOGGLE_SIDEBAR' })}
          className="w-8 h-8 rounded-lg text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-800 flex items-center justify-center"
          title="Toggle sidebar"
        >
          <ChevronLeft size={14} />
        </button>
      </div>
    </div>
  )
}
