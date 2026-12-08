import js from '@eslint/js';
import globals from 'globals';
import reactHooks from 'eslint-plugin-react-hooks';
import tseslint from 'typescript-eslint';

// Imports flow features → layout → common → ui.
const APP_LAYERS = ['@/features/*', '@/store/*', '@/api/*', '@/services/*'];
const BOUNDARY_MESSAGE = 'Shared components must not depend on features, store or API.';

function restrictImports(group) {
  return { 'no-restricted-imports': ['error', { patterns: [{ group, message: BOUNDARY_MESSAGE }] }] };
}

export default tseslint.config(
  { ignores: ['dist', 'node_modules'] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ['**/*.{ts,tsx}'],
    languageOptions: {
      ecmaVersion: 2020,
      globals: globals.browser,
    },
    plugins: {
      'react-hooks': reactHooks,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_' }],
    },
  },
  {
    files: ['src/components/ui/**/*.{ts,tsx}'],
    rules: restrictImports([...APP_LAYERS, '@/components/common/*', '@/components/layout/*']),
  },
  {
    files: ['src/components/common/**/*.{ts,tsx}'],
    rules: restrictImports([...APP_LAYERS, '@/components/layout/*']),
  },
);
