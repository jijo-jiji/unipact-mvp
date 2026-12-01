import { isNativeApp } from '../native/platform';

const toBase64 = (blob) => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(String(reader.result).split(',')[1]);
  reader.onerror = reject;
  reader.readAsDataURL(blob);
});

// Show or save a file the API sent (PDF forms, transcripts, invoices, CSV exports).
// Website: open it in a new tab (`download: true` saves it instead). Phone app: save it to the app's cache and
// open the share sheet, from which people open it in a PDF viewer, save it to Files, or send it on.
export const openFile = async (blob, filename, { download = false } = {}) => {
  if (isNativeApp) {
    const [{ Filesystem, Directory }, { Share }] = await Promise.all([import('@capacitor/filesystem'), import('@capacitor/share')]);
    const { uri } = await Filesystem.writeFile({ path: filename, data: await toBase64(blob), directory: Directory.Cache });
    await Share.share({ title: filename, url: uri });
    return;
  }
  const url = URL.createObjectURL(blob);
  if (download) {
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } else {
    window.open(url, '_blank', 'noopener');
  }
};
