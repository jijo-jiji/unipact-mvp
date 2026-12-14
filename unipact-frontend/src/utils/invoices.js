import api from '../api/client';

// An error to a PDF request arrives as a file too: turn it back into the JSON the rest of the app expects
const readableError = async (error) => {
  const { response } = error;
  if (response?.data instanceof Blob) {
    try {
      response.data = JSON.parse(await response.data.text());
    } catch {
      response.data = {};
    }
  }
  return error;
};

const fetchPdf = async (request) => {
  try {
    return (await request).data;
  } catch (error) {
    throw await readableError(error);
  }
};

const save = (blob, filename) => {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
};

// Fetched through the API client (not a plain link) so an expired sign-in is refreshed first
const download = async (path, filename) => save(await fetchPdf(api.get(path, { responseType: 'blob' })), filename);

export const downloadInvoice = (invoice) => download(`/payments/invoices/${invoice.id}/pdf/`, `${invoice.number}.pdf`);

export const downloadQuotation = (quotation) =>
  download(`/payments/quotations/${quotation.id}/pdf/`, `${quotation.number || 'draft-quotation'}.pdf`);

// UniPact's official receipt for a payment (not the client's own transfer slip)
export const downloadReceipt = (payment) =>
  download(`/payments/receipts/${payment.id}/pdf/`, `${payment.receipt_number || `receipt-TX-${payment.id}`}.pdf`);

export const downloadDocument = (document) =>
  download(`/payments/documents/${document.id}/pdf/`, `${document.number.replaceAll('/', '-')}.pdf`);

// What a document would look like, marked DRAFT. Nothing is saved.
export const previewDocument = async (body) =>
  save(await fetchPdf(api.post('/payments/documents/preview/', body, { responseType: 'blob' })), 'draft.pdf');
