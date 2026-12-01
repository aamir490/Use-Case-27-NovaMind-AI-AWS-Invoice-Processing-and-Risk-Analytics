import { useEffect } from 'react'
import { useQuery, useQueryClient, useMutation } from '@tanstack/react-query'
import { useToastStore, useUploadStore } from '../store'
import { getInvoices, getInvoice, getInvoiceStatus, deleteInvoice, reviewInvoice } from '../services/api'
import type { FilterState, ReviewDecision } from '../types'

const terminalStatusNotified = new Set<string>()

export function useInvoices(filters: FilterState = {}) {
  return useQuery({
    queryKey: ['invoices', filters],
    queryFn:  () => getInvoices(filters),
    staleTime: 15_000,
  })
}

export function useInvoice(id: string) {
  return useQuery({
    queryKey: ['invoice', id],
    queryFn:  () => getInvoice(id),
    enabled:  !!id,
  })
}

export function useInvoiceStatus(id: string, enabled = true) {
  const qc = useQueryClient()
  const query = useQuery({
    queryKey: ['invoiceStatus', id],
    queryFn:  () => getInvoiceStatus(id),
    enabled:  !!id && enabled,
    refetchInterval: (query) => {
      const status = query.state.data?.status
      // Keep polling while still processing
      if (!status || status === 'PENDING' || status === 'PROCESSING') return 3000
      return false
    },
  })
  const status = query.data?.status
  useEffect(() => {
    if (status !== 'COMPLETED' && status !== 'FAILED') return
    const store = useUploadStore.getState()
    if (store.activeUploads[id]?.status === 'processing') {
      store.updateUpload(id, 100, status === 'COMPLETED' ? 'completed' : 'failed')
      if (!terminalStatusNotified.has(id)) {
        terminalStatusNotified.add(id)
        useToastStore.getState().addToast(status === 'COMPLETED' ? 'success' : 'error', status === 'COMPLETED' ? 'Invoice processing completed.' : 'Invoice processing failed. Check the invoice status for details.')
      }
    }
    void qc.invalidateQueries({ queryKey: ['invoice', id] })
    void qc.invalidateQueries({ queryKey: ['invoices'] })
    void qc.invalidateQueries({ queryKey: ['analytics'] })
  }, [id, status, qc])
  return query
}

export function useDeleteInvoice() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: deleteInvoice,
    onSuccess: (_data, id) => {
      qc.removeQueries({ queryKey: ['invoice', id], exact: true })
      qc.removeQueries({ queryKey: ['invoiceStatus', id], exact: true })
      qc.invalidateQueries()
    },
  })
}

export function useReviewInvoice() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, decision, processedAt }: { id: string; decision: ReviewDecision; processedAt: string }) =>
      reviewInvoice(id, decision, processedAt),
    onSettled: (_data, _error, variables) => {
      // Refetch, rather than restoring a cached invoice that might have been deleted.
      return Promise.all([
        qc.invalidateQueries({ queryKey: ['invoice', variables.id], exact: true }),
        qc.invalidateQueries({ queryKey: ['invoices'] }),
      ])
    },
  })
}
