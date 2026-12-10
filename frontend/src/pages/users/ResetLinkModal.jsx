import { Copy } from 'lucide-react'
import { Button, Modal, useToast } from '../../components/ui'
import { useSettings } from '../../context/SettingsContext'

export function ResetLinkModal({ resetResult, onClose }) {
  const toast = useToast()
  const { fmtDateTime } = useSettings()

  return (
    <Modal
      open={Boolean(resetResult)}
      onClose={onClose}
      title={`Password Reset — ${resetResult?.user?.name || ''}`}
      size="md"
      footer={<Button onClick={onClose}>Done</Button>}
    >
      {resetResult && (
        <div className="space-y-4 text-xs">
          <p className="text-slate-600">{resetResult.message}</p>
          {resetResult.reset_url && (
            <div className="space-y-2">
              <p className="font-semibold text-slate-800">
                Single-use reset link (expires {fmtDateTime(resetResult.expires_at)}):
              </p>
              <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                <code className="flex-1 break-all font-mono text-[11px] text-slate-800">
                  {resetResult.reset_url}
                </code>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    navigator.clipboard?.writeText(resetResult.reset_url)
                    toast.success('Reset link copied to clipboard.')
                  }}
                >
                  <Copy className="h-3.5 w-3.5" />
                  Copy
                </Button>
              </div>
            </div>
          )}
        </div>
      )}
    </Modal>
  )
}
