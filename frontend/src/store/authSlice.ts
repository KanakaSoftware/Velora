import { createSlice, type PayloadAction } from '@reduxjs/toolkit';

export interface AuthUser {
  email: string;
}

interface AuthState {
  isAuthenticated: boolean;
  authInitialized: boolean;
  user: AuthUser | null;
}

const initialState: AuthState = {
  isAuthenticated: false,
  authInitialized: false,
  user: null,
};

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    setUser(state, action: PayloadAction<AuthUser | null>) {
      state.user = action.payload;
      state.isAuthenticated = action.payload !== null;
    },
    setAuthInitialized(state) {
      state.authInitialized = true;
    },
  },
});

export const { setUser, setAuthInitialized } = authSlice.actions;
export default authSlice.reducer;
