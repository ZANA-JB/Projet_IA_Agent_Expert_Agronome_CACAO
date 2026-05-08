import { useContext } from 'react';
import { Link, useLocation } from 'react-router-dom';
import AuthContext from '../context/AuthContext';

const Navbar = () => {
  const { isAuthenticated, logout } = useContext(AuthContext);
  const location = useLocation();

  if (['/', '/login', '/register'].includes(location.pathname)) {
    return null;
  }

  return (
    <nav className='bg-green-800 text-white py-3 shadow-sm'>
      <div className='container mx-auto flex items-center justify-between px-3'>
        <div className='font-bold text-lg'>Feedback Hub</div>
        <div className='flex gap-3 items-center'>
          {!isAuthenticated ? (
            <>
              <Link to='/login' className='hover:text-yellow-200'>Connexion</Link>
              <Link to='/register' className='hover:text-yellow-200'>Inscription</Link>
            </>
          ) : (
            <>
              <Link to='/dashboard' className='hover:text-yellow-200'>Dashboard</Link>
              <Link to='/feedbacks' className='hover:text-yellow-200'>Feedbacks</Link>
              <Link to='/feedbacks/all' className='hover:text-yellow-200'>Tous les feedbacks</Link>
              <Link to='/report/generate' className='hover:text-yellow-200'>Rapport</Link>
              <button onClick={logout} className='ml-2 px-3 py-1 bg-red-600 rounded hover:bg-red-500'>Déconnexion</button>
            </>
          )}
        </div>
      </div>
    </nav>
  );
};

export default Navbar;
