import api from '../api/client';
import { openFile } from './openFile';

// Fetched through the API client (not a plain link) so an expired sign-in is refreshed first
export const downloadInvoice = async (invoice) => {
  const res = await api.get(`/payments/invoices/${invoice.id}/pdf/`, { responseType: 'blob' });
  await openFile(res.data, `${invoice.number}.pdf`, { download: true });
};

export const downloadQuotation = async (quotation) => {
  const res = await api.get(`/payments/quotations/${quotation.id}/pdf/`, { responseType: 'blob' });
  await openFile(res.data, `${quotation.number || 'draft-quotation'}.pdf`, { download: true });
};
