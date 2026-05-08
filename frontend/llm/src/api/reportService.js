import axiosInstance from './axiosInstance';

export const getSummary = () => axiosInstance.get('/api/summary').then(r => r.data);
export const getRegion = () => axiosInstance.get('/api/region').then(r => r.data);
export const getPeriod = (startDate, endDate) => axiosInstance.get(`/api/period?start_date=${startDate}&end_date=${endDate}`).then(r => r.data);
export const getSeverity = () => axiosInstance.get('/api/severity').then(r => r.data);
export const getProductionImpact = () => axiosInstance.get('/api/production-impact').then(r => r.data);
export const getSummaryPDF = () => axiosInstance.get('/api/summary/pdf', { responseType: 'blob' }).then(r => r.data);
