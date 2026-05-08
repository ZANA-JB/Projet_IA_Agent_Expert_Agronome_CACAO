import { useContext, useEffect } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import AuthContext from '../context/AuthContext';

const AuthGuard = ({ children }) => {
  const { token, isAuthenticated, isTokenValid, logout } = useContext(AuthContext);
  const location = useLocation();

  useEffect(() => {
    if (!token || !isAuthenticated || !isTokenValid()) {
      logout();
    }
  }, [token, isAuthenticated, isTokenValid, logout]);

  if (!token || !isAuthenticated || !isTokenValid()) {
    return <Navigate to='/login' replace state={{ from: location }} />;
  }

  return <>{children}</>;
};

export default AuthGuard;
