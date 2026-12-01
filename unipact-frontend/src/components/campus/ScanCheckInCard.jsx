import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ScanLine } from 'lucide-react';
import { isNativeApp } from '../../native/platform';
import { checkinPath, scanCheckin } from '../../native/scan';
import { useToast } from '../../context/ToastContext';

// Phone app only: scan an activity's check-in QR without leaving the app
const ScanCheckInCard = () => {
  const navigate = useNavigate();
  const { showToast } = useToast();
  const [busy, setBusy] = useState(false);
  if (!isNativeApp) return null;

  const scan = async () => {
    setBusy(true);
    try {
      const text = await scanCheckin();
      if (!text) return;
      const path = checkinPath(text);
      if (path) navigate(path);
      else showToast("That isn't a UniPact check-in code.", 'error');
    } catch {
      // Closed the scanner, or the camera isn't available
    } finally { setBusy(false); }
  };

  return (
    <button type="button" onClick={scan} disabled={busy}
      className="w-full flex items-center gap-4 rounded-2xl bg-[#0B1E63] text-white px-5 py-4 text-left shadow-sm">
      <span className="w-11 h-11 rounded-xl bg-[#00AEEF] text-[#0A1748] flex items-center justify-center shrink-0"><ScanLine size={22} aria-hidden="true" /></span>
      <span>
        <span className="block font-heading font-bold text-lg">Scan to check in</span>
        <span className="block text-sm text-white/75">At an activity, scan the QR code the committee shows.</span>
      </span>
    </button>
  );
};

export default ScanCheckInCard;
