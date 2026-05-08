import { useContext } from 'react';
import AuthContext from '../context/AuthContext';

const Profile = () => {
  const { user, logout } = useContext(AuthContext);

  return (
    <main className='container mx-auto my-8 p-4'>
      <h1 className='text-3xl font-bold mb-4'>Mon profil</h1>
      {user ? (
        <div className='space-y-2'>
          <div>Email : {user.email || 'N/A'}</div>
          <div>Utilisateur : {user.username || 'N/A'}</div>
          <div>Nom complet : {user.full_name || 'N/A'}</div>
          <button onClick={logout} className='mt-4 px-4 py-2 bg-red-600 text-white rounded hover:bg-red-500'>Se déconnecter</button>
        </div>
      ) : (
        <div>Utilisateur non défini.</div>
      )}
    </main>
  );
};

export default Profile;
