import axiosInstance from './axiosInstance';

export const getIssues = () => axiosInstance.get('/api/analysis/issues').then(r => r.data);
export const getRecommendations = () => axiosInstance.get('/api/analysis/recommendations').then(r => {
  const data = r.data;
  if (Array.isArray(data)) return data;
  if (data && Array.isArray(data.recommendations)) return data.recommendations;
  if (data && Array.isArray(data.data)) return data.data;
  return [];
});
