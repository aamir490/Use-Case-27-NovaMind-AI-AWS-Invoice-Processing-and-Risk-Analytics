import { useState, useCallback } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { uploadInvoice, validateFile } from '../services/upload'
import { useToastStore, useUploadStore } from '../store'

export function useUpload() {
  const qc = useQueryClient()
  const { addUpload, updateUpload, removeUpload } = useUploadStore()
  const [error, setError] = useState<string | null>(null)

  const upload = useCallback(async (file: File) => {
    setError(null)

    const validationError = validateFile(file)
    if (validationError) {
      setError(validationError)
      useToastStore.getState().addToast('error', `Upload failed: ${validationError}`)
      return null
    }

    let invoiceId = ''
    const tempId = `temp_${crypto.randomUUID()}`
    try {
      // Placeholder id before we know the real one
      addUpload(tempId, file.name)

      const { invoiceId: id } = await uploadInvoice(file, (pct) => {
        updateUpload(tempId, pct, 'uploading')
      })

      invoiceId = id
      removeUpload(tempId)
      addUpload(invoiceId, file.name)
      updateUpload(invoiceId, 100, 'processing')

      // Invalidate invoice list so it refreshes with the new pending entry
      qc.invalidateQueries({ queryKey: ['invoices'] })
      useToastStore.getState().addToast('success', 'Invoice uploaded and submitted for processing.')

      return invoiceId
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Upload failed'
      setError(msg)
      useToastStore.getState().addToast('error', `Upload failed: ${msg}`)
      removeUpload(tempId)
      if (invoiceId) removeUpload(invoiceId)
      return null
    }
  }, [addUpload, updateUpload, removeUpload, qc])

  return { upload, error }
}
