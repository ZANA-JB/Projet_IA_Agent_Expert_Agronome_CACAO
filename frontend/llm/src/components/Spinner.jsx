const Spinner = ({ message = 'Chargement...' }) => (
  <div className='flex items-center justify-center p-4 bg-white rounded-lg shadow-sm border border-blue-100'>
    <div className='w-10 h-10 border-4 border-blue-300 border-t-blue-700 rounded-full animate-spin' />
    <span className='ml-3 text-base font-semibold text-blue-900'>{message}</span>
  </div>
);

export default Spinner;
