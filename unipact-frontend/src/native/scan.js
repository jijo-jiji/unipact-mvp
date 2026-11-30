// The phone app's own QR scanner, for activity and workshop check-in. (On the website people scan the QR with
// their camera app instead, which opens the same link.)
import { CapacitorBarcodeScanner, CapacitorBarcodeScannerTypeHint } from '@capacitor/barcode-scanner';

// Check-in links only: /campus/checkin/<code> (club activities) and /w/<code> (workshops)
export const checkinPath = (text) => {
  try {
    const { pathname } = new URL(text);
    return /^\/(campus\/checkin|w)\/[\w-]+\/?$/.test(pathname) ? pathname : null;
  } catch {
    return null;
  }
};

export const scanCheckin = async () => {
  const { ScanResult } = await CapacitorBarcodeScanner.scanBarcode({
    hint: CapacitorBarcodeScannerTypeHint.QR_CODE,
    scanInstructions: 'Point your camera at the check-in QR code',
  });
  return ScanResult || '';
};
