import React, { useCallback, useState } from 'react'
import { useDropzone } from 'react-dropzone'
import {
  FileText,
  Image,
  Upload,
  X,
  CheckCircle,
  AlertCircle,
  Loader2,
  Trash2,
  Eye,
  ChevronDown,
  ChevronUp,
} from 'lucide-react'
import clsx from 'clsx'
import toast from 'react-hot-toast'
import { documentsApi } from '@/services/api'
import { useApp } from '@/contexts/AppContext'
import type { DocumentSummary } from '@/types'

const ACCEPTED: Record<string, string[]> = {
  'application/pdf': ['.pdf'],
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
  'image/png': ['.png'],
  'image/jpeg': ['.jpg', '.jpeg'],
  'image/tiff': ['.tiff', '.tif'],
  'image/bmp': ['.bmp'],
  'image/webp': ['.webp'],
}

function FileIcon({ type }: { type: string }) {
  if (type.includes('pdf')) return <FileText size={16} className="text-red-500" />
  if (type.includes('word') || type.includes('docx')) return <FileText size={16} className="text-blue-600" />
  return <Image size={16} className="text-blue-500" />
}

function StatusIcon({ status }: { status: string }) {
  switch (status) {
    case 'completed': return <CheckCircle size={14} className="text-green-500" />
    case 'failed': return <AlertCircle size={14} className="text-red-500" />
    case 'processing':
    case 'pending': return <Loader2 size={14} className="text-brand-500 animate-spin" />
    default: return null
  }
}

function DocCard({ doc, selected, onToggle, onDelete }: {
  doc: DocumentSummary
  selected: boolean
  onToggle: () => void
  onDelete: () => void
}) {
  const [showInfo, setShowInfo] = useState(false)

  return (
    <div
      className={clsx(
        'rounded-lg border p-2.5 transition-all cursor-pointer',
        selected
          ? 'border-brand-400 bg-brand-50 dark:bg-brand-900/20'
          : 'border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 hover:border-brand-300'
      )}
      onClick={onToggle}
    >
      <div className="flex items-start gap-2">
        <FileIcon type={doc.filename} />
        <div className="flex-1 min-w-0">
          <p className="text-xs font-medium text-gray-800 dark:text-gray-100 truncate">
            {doc.filename}
          </p>
          <div className="flex items-center gap-1.5 mt-0.5">
            <StatusIcon status={doc.status} />
            <span className="text-xs text-gray-400">
              {doc.page_count} page{doc.page_count !== 1 ? 's' : ''}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={(e) => { e.stopPropagation(); setShowInfo((v) => !v) }}
            className="p-1 text-gray-400 hover:text-brand-500 transition-colors"
          >
            {showInfo ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
          </button>
          <button
            onClick={(e) => { e.stopPropagation(); onDelete() }}
            className="p-1 text-gray-400 hover:text-red-500 transition-colors"
          >
            <Trash2 size={12} />
          </button>
        </div>
      </div>

      {showInfo && (
        <div className="mt-2 pt-2 border-t border-gray-100 dark:border-gray-700 text-xs text-gray-500 dark:text-gray-400 space-y-0.5">
          <p>ID: <span className="font-mono">{doc.document_id.slice(0, 8)}…</span></p>
          <p>Status: <span className="capitalize">{doc.status}</span></p>
        </div>
      )}
    </div>
  )
}

export default function DocumentUpload() {
  const { state, dispatch } = useApp()
  const [uploading, setUploading] = useState(false)
  const [ocrEngine, setOcrEngine] = useState<'auto' | 'easyocr' | 'tesseract'>('auto')
  const [enhanceImages, setEnhanceImages] = useState(true)

  const onDrop = useCallback(async (accepted: File[]) => {
    if (!accepted.length) return
    setUploading(true)

    for (const file of accepted) {
      const toastId = toast.loading(`Uploading ${file.name}…`)
      try {
        const result = await documentsApi.upload(file, {
          ocr_engine: ocrEngine,
          enhance_images: enhanceImages,
        })
        const summary: DocumentSummary = {
          document_id: result.document_id,
          filename: result.filename,
          page_count: 0,
          status: result.status,
          created_at: new Date().toISOString(),
        }
        dispatch({ type: 'ADD_DOCUMENT', payload: summary })
        toast.success(result.message, { id: toastId })
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : 'Upload failed'
        toast.error(msg, { id: toastId })
      }
    }
    setUploading(false)
  }, [ocrEngine, enhanceImages, dispatch])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: ACCEPTED,
    disabled: uploading,
    maxSize: 50 * 1024 * 1024,
  })

  const handleDelete = async (docId: string) => {
    try {
      await documentsApi.delete(docId)
      dispatch({ type: 'REMOVE_DOCUMENT', payload: docId })
      toast.success('Document deleted')
    } catch {
      toast.error('Failed to delete document')
    }
  }

  return (
    <div className="flex flex-col h-full p-3 gap-3">
      {/* Dropzone */}
      <div
        {...getRootProps()}
        className={clsx(
          'rounded-xl border-2 border-dashed p-4 text-center cursor-pointer transition-all',
          isDragActive
            ? 'border-brand-400 bg-brand-50 dark:bg-brand-900/20'
            : 'border-gray-300 dark:border-gray-600 hover:border-brand-400 hover:bg-gray-50 dark:hover:bg-gray-800/50',
          uploading && 'opacity-50 cursor-not-allowed'
        )}
      >
        <input {...getInputProps()} />
        <div className="flex flex-col items-center gap-2">
          {uploading ? (
            <Loader2 size={24} className="text-brand-500 animate-spin" />
          ) : (
            <Upload size={24} className="text-gray-400" />
          )}
          <div>
            <p className="text-sm font-medium text-gray-700 dark:text-gray-300">
              {isDragActive ? 'Drop files here' : 'Upload documents'}
            </p>
            <p className="text-xs text-gray-400 mt-0.5">
              PDF, DOCX, JPEG, PNG, TIFF, BMP, WEBP · Max 50MB
            </p>
          </div>
        </div>
      </div>

      {/* OCR Options */}
      <div className="bg-gray-50 dark:bg-gray-800/50 rounded-lg p-2.5 space-y-2">
        <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">
          OCR Settings
        </p>
        <div className="flex items-center justify-between">
          <label className="text-xs text-gray-600 dark:text-gray-300">Engine</label>
          <select
            value={ocrEngine}
            onChange={(e) => setOcrEngine(e.target.value as typeof ocrEngine)}
            className="text-xs bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 rounded px-2 py-1 text-gray-700 dark:text-gray-200"
          >
            <option value="auto">Auto (recommended)</option>
            <option value="easyocr">EasyOCR (low-quality scans)</option>
            <option value="tesseract">Tesseract (clean docs)</option>
          </select>
        </div>
        <div className="flex items-center justify-between">
          <label className="text-xs text-gray-600 dark:text-gray-300">Enhance images</label>
          <button
            onClick={() => setEnhanceImages((v) => !v)}
            className={clsx(
              'relative w-9 h-5 rounded-full transition-colors',
              enhanceImages ? 'bg-brand-500' : 'bg-gray-300 dark:bg-gray-600'
            )}
          >
            <span
              className={clsx(
                'absolute top-0.5 left-0.5 w-4 h-4 bg-white rounded-full shadow transition-transform',
                enhanceImages && 'translate-x-4'
              )}
            />
          </button>
        </div>
      </div>

      {/* Document list */}
      <div className="flex-1 overflow-y-auto space-y-2">
        {state.documents.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-2 py-8 text-center">
            <FileText size={32} className="text-gray-300 dark:text-gray-600" />
            <p className="text-xs text-gray-400">No documents yet</p>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between">
              <p className="text-xs text-gray-500">
                {state.documents.length} document{state.documents.length !== 1 ? 's' : ''}
              </p>
              {state.selectedDocumentIds.length > 0 && (
                <p className="text-xs text-brand-500 font-medium">
                  {state.selectedDocumentIds.length} selected for chat
                </p>
              )}
            </div>
            {state.documents.map((doc) => (
              <DocCard
                key={doc.document_id}
                doc={doc}
                selected={state.selectedDocumentIds.includes(doc.document_id)}
                onToggle={() => dispatch({ type: 'TOGGLE_DOCUMENT_SELECTION', payload: doc.document_id })}
                onDelete={() => handleDelete(doc.document_id)}
              />
            ))}
          </>
        )}
      </div>
    </div>
  )
}
