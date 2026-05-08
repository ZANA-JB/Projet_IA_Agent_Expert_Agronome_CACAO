import axiosInstance from './axiosInstance';

export const pingServer = () => axiosInstance.get('/');
