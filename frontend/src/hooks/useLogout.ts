import { useCallback } from 'react';
import { useNavigate } from 'react-router-dom';

import { authApi } from '../api';

/** Ends the session and opens the login page, also when the server cannot be reached. */
export const useLogout = () => {
  const navigate = useNavigate();
  return useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // The login page follows either way.
    }
    navigate('/login');
  }, [navigate]);
};
