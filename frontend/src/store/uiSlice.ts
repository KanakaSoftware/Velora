import { createSlice } from '@reduxjs/toolkit';

interface UiState {
  /** The Spec changes panel on Specs. */
  chatPanelOpen: boolean;
}

const initialState: UiState = {
  chatPanelOpen: false,
};

const uiSlice = createSlice({
  name: 'ui',
  initialState,
  reducers: {
    openChatPanel(state) {
      state.chatPanelOpen = true;
    },
    closeChatPanel(state) {
      state.chatPanelOpen = false;
    },
  },
});

export const { openChatPanel, closeChatPanel } = uiSlice.actions;
export default uiSlice.reducer;
