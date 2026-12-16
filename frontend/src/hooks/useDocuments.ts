import { useCallback, useMemo, useState, type DragEvent } from 'react'
import { ApiError, api } from '../services/api'
import type { DocumentSummary } from '../types/api'

export function useDocuments(setError: (error: string) => void) {
  const [documents, setDocuments] = useState<DocumentSummary[]>([])
  const [loading, setLoading] = useState(false)
  const [apiOnline, setApiOnline] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [filter, setFilter] = useState('')
  const filteredDocuments = useMemo(
    () => documents.filter(document => document.filename.toLowerCase().includes(filter.toLowerCase())),
    [documents, filter],
  )

  const refresh = useCallback(async () => {
    setLoading(true)
    setError('')
    const [docsResult, healthResult] = await Promise.allSettled([api.listDocuments(), api.health()])
    if (healthResult.status === 'fulfilled') setApiOnline(healthResult.value.status === 'ok')
    else {
      setApiOnline(false)
      setError((healthResult.reason as Error).message)
    }
    if (docsResult.status === 'fulfilled') setDocuments(docsResult.value)
    else {
      const error = docsResult.reason as ApiError
      if (error.status === 403) {
        setDocuments([])
        setError('Document management requires an admin API key. Assistant access is still available.')
      } else setError(error.message)
    }
    setLoading(false)
  }, [setError])

  const upload = useCallback(async (files: FileList | File[], onUploaded: (message: string) => void) => {
    const file = Array.from(files)[0]
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.md')) {
      setError('Only Markdown (.md) files are accepted.')
      return
    }
    setUploading(true)
    setError('')
    try {
      const result = await api.uploadDocument(file)
      await refresh()
      setError('')
      onUploaded(`${file.name} added · ${result.chunks} sections indexed`)
    } catch (error) {
      setError((error as Error).message)
    } finally {
      setUploading(false)
    }
  }, [refresh, setError])

  const remove = useCallback(async (document: DocumentSummary) => {
    if (!window.confirm(`Delete ${document.filename} and its indexed content?`)) return
    setError('')
    try {
      await api.deleteDocument(document.document_id)
      setDocuments(current => current.filter(item => item.document_id !== document.document_id))
    } catch (error) {
      setError((error as Error).message)
    }
  }, [setError])

  function onDrop(event: DragEvent, onUploaded: (message: string) => void) {
    event.preventDefault()
    void upload(event.dataTransfer.files, onUploaded)
  }

  function clear() {
    setDocuments([])
    setFilter('')
    setApiOnline(false)
  }

  return { documents, filteredDocuments, loading, apiOnline, uploading, filter, setFilter, refresh, upload, remove, onDrop, clear }
}
