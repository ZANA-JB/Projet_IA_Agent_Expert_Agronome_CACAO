import axiosInstance from './axiosInstance';

export const postFeedback = (payload) => axiosInstance.post('/api/feedbacks', payload);
export const getMyFeedbacks = (params) => axiosInstance.get('/api/feedbacks', { params });
export const getAllFeedbacks = (params) => axiosInstance.get('/api/feedbacks/all', { params });
