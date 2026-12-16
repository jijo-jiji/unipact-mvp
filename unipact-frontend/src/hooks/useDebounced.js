import { useEffect, useState } from 'react';

// The value, once it has stopped changing for `delay` ms: for search boxes that query the server as you type
export const useDebounced = (value, delay = 400) => {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(t);
  }, [value, delay]);
  return debounced;
};
