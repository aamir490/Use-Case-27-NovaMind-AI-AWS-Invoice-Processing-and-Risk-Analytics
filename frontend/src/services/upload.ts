import axios from 'axios'
import { requestUploadUrl } from './api'

const FILE_LIMITS: Record<string, number> = {
  'image/png': 3_750_000,
  'image/jpeg': 3_750_000,
  'application/pdf': 4_500_000,
}

export function validateFile(file: File): string | null {
  if (!Object.prototype.hasOwnProperty.call(FILE_LIMITS, file.type)) {
    return 'Unsupported file type. Allowed: PNG, JPG, PDF'
  }
  const limit = FILE_LIMITS[file.type]
  if (file.size <= 0 || file.size > limit) {
    return `File must be non-empty and at most ${limit / 1_000_000} MB`
  }
  return null
}

export async function uploadInvoice(
  file: File,
  onProgress: (pct: number) => void,
): Promise<{ invoiceId: string; jobId: string }> {
  const validationError = validateFile(file)
  if (validationError) throw new Error(validationError)

  // 1. Get pre-signed URL from API
  const { invoice_id, job_id, upload_url, upload_fields } = await requestUploadUrl(file.name, file.type)

  // 2. Upload directly to S3 with the server-issued POST policy.
  const form = new FormData()
  Object.entries(upload_fields).forEach(([key, value]) => form.append(key, value))
  form.append('file', file)
  await axios.post(upload_url, form, {
    onUploadProgress: (evt) => {
      const pct = evt.total ? Math.round((evt.loaded / evt.total) * 100) : 0
      onProgress(pct)
    },
  })

  return { invoiceId: invoice_id, jobId: job_id }
}
