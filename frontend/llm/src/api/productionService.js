import axiosInstance from './axiosInstance';

export const getCommercial = () => axiosInstance.get('/api/commercial').then(r => r.data);
