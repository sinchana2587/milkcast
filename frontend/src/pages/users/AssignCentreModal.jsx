import { useEffect, useState } from 'react'
import { Button, FormAlert, FormField, Modal, Select, useToast } from '../../components/ui'
import { usersService } from '../../services/usersService'
import { extractApiError } from '../../utils/errors'

export function AssignCentreModal({ open, onClose, userTarget, centres, onSaved }) {
  const toast = useToast()
  const [centreId, setCentreId] = useState('')
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState(null)

  useEffect(() => {
    if (open && userTarget) {
      setCentreId(userTarget.centre_id ? String(userTarget.centre_id) : '')
      setFormError(null)
    }
  }, [open, userTarget])

  const handleSave = async () => {
    if (!userTarget) return
    setSaving(true)
    setFormError(null)
    try {
      await usersService.assignCentre(userTarget.id, centreId ? Number(centreId) : null)
      toast.success(`Centre assignment updated for ${userTarget.name}.`)
      onSaved()
      onClose()
    } catch (err) {
      setFormError(extractApiError(err).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Assign Centre — ${userTarget?.name || ''}`}
      size="sm"
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button onClick={handleSave} loading={saving}>
            Save Assignment
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <FormAlert message={formError} />
        <FormField label="Collection Centre" htmlFor="assign-centre-select">
          <Select
            id="assign-centre-select"
            value={centreId}
            onChange={(e) => setCentreId(e.target.value)}
          >
            <option value="">Unassigned</option>
            {centres.map((c) => (
              <option key={c.id} value={c.id}>
                {c.centre_code} — {c.name}
              </option>
            ))}
          </Select>
        </FormField>
      </div>
    </Modal>
  )
}
