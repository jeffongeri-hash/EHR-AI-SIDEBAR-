import React from 'react'
import { Trash2, RotateCcw } from 'lucide-react'
import MessageList from './MessageList'
import ChatInput from './ChatInput'
import ModelSelector from './ModelSelector'
import { useChat } from '@/hooks/useChat'
import { useApp } from '@/contexts/AppContext'

export default function ChatInterface() {
  const { state, dispatch } = useApp()
  const { sendMessage, stopGeneration, clearChat } = useChat()

  return (
    <div className="flex flex-col h-full bg-gray-50 dark:bg-gray-950">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-2.5 bg-white dark:bg-gray-900 border-b border-gray-200 dark:border-gray-700">
        <div className="flex items-center gap-2">
          <h1 className="text-sm font-semibold text-gray-800 dark:text-gray-100">
            EHR AI Chat
          </h1>
          {state.selectedDocumentIds.length > 0 && (
            <span className="text-xs bg-brand-100 dark:bg-brand-900/30 text-brand-600 dark:text-brand-400 rounded-full px-2 py-0.5">
              {state.selectedDocumentIds.length} doc{state.selectedDocumentIds.length > 1 ? 's' : ''} attached
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <ModelSelector />
          {state.messages.length > 0 && (
            <button
              onClick={clearChat}
              title="Clear conversation"
              className="p-1.5 text-gray-400 hover:text-red-500 rounded-lg hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors"
            >
              <Trash2 size={15} />
            </button>
          )}
        </div>
      </div>

      {/* Messages */}
      <MessageList messages={state.messages} />

      {/* Input */}
      <ChatInput
        onSend={sendMessage}
        onStop={stopGeneration}
        onAttach={() => dispatch({ type: 'SET_TAB', payload: 'documents' })}
        isLoading={state.isLoading}
        selectedDocumentCount={state.selectedDocumentIds.length}
      />
    </div>
  )
}
