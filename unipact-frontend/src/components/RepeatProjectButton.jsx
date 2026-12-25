import React, { useState } from 'react';
import { Loader2, Repeat } from 'lucide-react';
import api from '../api/client';
import { useToast } from '../context/ToastContext';
import { getErrorMessage } from '../utils/format';
import ConfirmationModal from './ConfirmationModal';

// A monthly package is one project a month; this orders the next one
const RepeatProjectButton = ({ campaign, onRepeated }) => {
  const { showToast } = useToast();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!campaign.can_repeat) return null;

  const repeat = async () => {
    setBusy(true);
    try {
      const res = await api.post(`/campaigns/${campaign.id}/repeat/`);
      showToast(`“${res.data.title}” is posted.`, 'success');
      onRepeated(res.data);
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not repeat this project.'), 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <button type="button" onClick={() => setAsking(true)} disabled={busy} className="btn-secondary btn-sm self-start shrink-0">
        {busy ? <Loader2 size={14} className="animate-spin" /> : <Repeat size={14} />} Repeat next month
      </button>
      <ConfirmationModal isOpen={asking} onClose={() => setAsking(false)} onConfirm={repeat} title="Repeat for next month?" confirmText="Repeat"
        message="This posts the same packages again as a new project, at today’s prices. The quotation is sent for approval before anything is paid." />
    </>
  );
};

export default RepeatProjectButton;
