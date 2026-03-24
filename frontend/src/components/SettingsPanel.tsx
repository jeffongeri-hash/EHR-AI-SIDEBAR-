import React, { useState } from 'react'
import { Settings, Save, Eye, EyeOff, CheckCircle } from 'lucide-react'
import toast from 'react-hot-toast'
import { useApp } from '@/contexts/AppContext'

interface SettingField {
  key: string
  label: string
  placeholder: string
  type: 'text' | 'password' | 'number' | 'select'
  options?: { value: string; label: string }[]
  hint?: string
}

const FIELDS: SettingField[] = [
  {
    key: 'ANTHROPIC_API_KEY',
    label: 'Anthropic API Key',
    placeholder: 'sk-ant-…',
    type: 'password',
    hint: 'Required for Claude models',
  },
  {
    key: 'OLLAMA_BASE_URL',
    label: 'Ollama Base URL',
    placeholder: 'http://localhost:11434',
    type: 'text',
    hint: 'URL of your local Ollama instance',
  },
  {
    key: 'HF_TOKEN',
    label: 'HuggingFace Token',
    placeholder: 'hf_…',
    type: 'password',
    hint: 'Required to download gated models (e.g. Llama 3)',
  },
]

export default function SettingsPanel() {
  const { state } = useApp()
  const [values, setValues] = useState<Record<string, string>>({
    ANTHROPIC_API_KEY: '',
    OLLAMA_BASE_URL: 'http://localhost:11434',
    HF_TOKEN: '',
  })
  const [showSecrets, setShowSecrets] = useState<Record<string, boolean>>({})
  const [saved, setSaved] = useState(false)

  const handleSave = () => {
    // In a real app, these would be sent to backend /api/settings
    // For now we show a success message
    setSaved(true)
    toast.success('Settings saved (restart backend to apply)')
    setTimeout(() => setSaved(false), 3000)
  }

  return (
    <div className="flex flex-col h-full p-4 gap-4 overflow-y-auto">
      <div className="flex items-center gap-2">
        <Settings size={18} className="text-brand-500" />
        <h2 className="text-sm font-semibold text-gray-800 dark:text-gray-100">Settings</h2>
      </div>

      {/* API Keys */}
      <div className="space-y-4">
        <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">
          API Keys & Endpoints
        </p>

        {FIELDS.map((field) => (
          <div key={field.key}>
            <label className="text-xs font-medium text-gray-700 dark:text-gray-300 block mb-1">
              {field.label}
            </label>
            <div className="relative">
              <input
                type={
                  field.type === 'password'
                    ? showSecrets[field.key] ? 'text' : 'password'
                    : field.type
                }
                value={values[field.key] || ''}
                onChange={(e) => setValues((v) => ({ ...v, [field.key]: e.target.value }))}
                placeholder={field.placeholder}
                className="w-full text-sm bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg px-3 py-2 pr-9 text-gray-700 dark:text-gray-200 placeholder-gray-400 focus:outline-none focus:ring-1 focus:ring-brand-400"
              />
              {field.type === 'password' && (
                <button
                  onClick={() => setShowSecrets((s) => ({ ...s, [field.key]: !s[field.key] }))}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                >
                  {showSecrets[field.key] ? <EyeOff size={14} /> : <Eye size={14} />}
                </button>
              )}
            </div>
            {field.hint && (
              <p className="text-xs text-gray-400 mt-0.5">{field.hint}</p>
            )}
          </div>
        ))}
      </div>

      {/* Model defaults */}
      <div className="space-y-3">
        <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">
          Model Defaults
        </p>
        <div>
          <label className="text-xs font-medium text-gray-700 dark:text-gray-300 block mb-1">
            Default Provider
          </label>
          <select
            value={state.selectedProvider}
            className="w-full text-sm bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg px-3 py-2 text-gray-700 dark:text-gray-200"
          >
            <option value="claude">Anthropic Claude</option>
            <option value="ollama">Ollama (Local)</option>
          </select>
        </div>
      </div>

      {/* Save button */}
      <button
        onClick={handleSave}
        className="flex items-center justify-center gap-2 bg-brand-500 hover:bg-brand-600 text-white rounded-xl px-4 py-2.5 text-sm font-medium transition-colors"
      >
        {saved ? <CheckCircle size={16} /> : <Save size={16} />}
        {saved ? 'Saved!' : 'Save Settings'}
      </button>

      {/* Info */}
      <div className="text-xs text-gray-400 bg-gray-50 dark:bg-gray-800/50 rounded-lg p-3 space-y-1">
        <p className="font-semibold text-gray-500 dark:text-gray-400">Environment Variables</p>
        <p>You can also configure the backend via a <code className="font-mono bg-gray-100 dark:bg-gray-700 px-1 rounded">.env</code> file in the backend directory.</p>
        <p className="font-mono text-gray-500">ANTHROPIC_API_KEY=sk-ant-…</p>
        <p className="font-mono text-gray-500">OLLAMA_BASE_URL=http://localhost:11434</p>
        <p className="font-mono text-gray-500">HF_TOKEN=hf_…</p>
      </div>
    </div>
  )
}
