import axiosInstance from './axiosInstance';

export const generateReport = (feedbackId) => axiosInstance.post('/api/generate-report', { feedback_id: feedbackId });
