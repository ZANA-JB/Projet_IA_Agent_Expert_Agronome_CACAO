import axiosInstance from './axiosInstance';

export const register = (data) =>
  axiosInstance.post('/api/auth/register', data, {
    headers: {
      'Content-Type': 'application/json',
    },
  });

export const login = (email, password) => {
  const body = new URLSearchParams();
  body.append('username', email);
  body.append('password', password);
  return axiosInstance.post('/api/auth/login', body.toString(), {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  });
};

