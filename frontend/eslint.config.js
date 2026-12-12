import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
    },
  },
  // The folders' dependency direction (docs/ANDROID_APP.md section 5.1); src/architecture.test.ts
  // checks the same on every test run.
  {
    files: ['src/screens/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [{
        group: ['**/api/*', '**/offline/*', '**/native/*', '**/app/*'],
        message: 'Screens get data through store/ only.',
      }] }],
    },
  },
  {
    files: ['src/flow/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [{
        group: ['**/api/*', '**/store/*', '!**/store/types', '**/offline/*', '**/native/*'],
        message: 'flow/ does no I/O: the hook gets the store functions it needs as an argument.',
      }] }],
    },
  },
  {
    files: ['src/{app,components,voice,i18n,design}/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [{
        group: ['**/api/*', '**/offline/*', '**/native/*'],
        message: 'Only store/ talks to the server, the offline log and the phone.',
      }] }],
    },
  },
])
