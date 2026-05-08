import { useNavigate } from 'react-router-dom';

const NotFound = () => {
  const navigate = useNavigate();
  return (
    <main className='container mx-auto my-16 p-4 text-center'>
      <h1 className='text-4xl font-bold text-red-700 mb-4'>Page introuvable</h1>
      <p className='mb-6'>La page que vous recherchez n'existe pas.</p>
      <button className='px-4 py-2 bg-blue-600 text-white rounded' onClick={() => navigate('/')}>Retour à l'accueil</button>
    </main>
  );
};

export default NotFound;
