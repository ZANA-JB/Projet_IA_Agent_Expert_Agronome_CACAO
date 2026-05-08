import { createContext, useEffect, useMemo, useState } from 'react';
import { jwtDecode } from 'jwt-decode';
import { useNavigate, useLocation } from 'react-router-dom';

const AuthContext = createContext({
  token: null,
  user: null,
  isAuthenticated: false,
  login: () => {},
  logout: () => {},
  isTokenValid: () => false,
});

const decodeUser = (token) => {
  try {
    return jwtDecode(token);
  } catch {
    return null;
  }
};

const isExpired = (token) => {
  if (!token) return true;
  try {
    const decoded = jwtDecode(token);
    if (!decoded || !decoded.exp) return true;
    return Date.now() / 1000 > decoded.exp;
  } catch {
    return true;
  }
};

export const AuthProvider = ({ children }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const [token, setToken] = useState(() => localStorage.getItem('access_token') || localStorage.getItem('token'));
  const [user, setUser] = useState(() => decodeUser(localStorage.getItem('access_token') || localStorage.getItem('token')));

  useEffect(() => {
    if (token && isExpired(token)) {
      localStorage.removeItem('token');
      setToken(null);
      setUser(null);
      if (location.pathname !== '/' && location.pathname !== '/home') {
        navigate('/login');
      }
    }
  }, [token, navigate, location.pathname]);

  const login = (newToken) => {
    localStorage.setItem('token', newToken);
    localStorage.setItem('access_token', newToken);
    setToken(newToken);
    setUser(decodeUser(newToken));
  };

  const logout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('access_token');
    setToken(null);
    setUser(null);
    navigate('/login');
  };

  const value = useMemo(
    () => ({
      token,
      user,
      isAuthenticated: !!token && !isExpired(token),
      login,
      logout,
      isTokenValid: () => !!token && !isExpired(token),
    }),
    [token, user]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export default AuthContext;
