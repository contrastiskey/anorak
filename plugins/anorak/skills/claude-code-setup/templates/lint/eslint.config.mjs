// Recommended ESLint config for a project that uses
// anorak:typescript-code-style. Save as eslint.config.mjs in the project
// root and install: npm i -D eslint typescript typescript-eslint @eslint/js
//
// typescript-eslint's strict-type-checked and stylistic-type-checked carry
// most of the skill's rules; the `rules` block adds the ones they leave off.
// The skill's linted.md lists every rule this config enables, by name.
//
// Run: npx eslint .
// @ts-check
import eslint from '@eslint/js';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  eslint.configs.recommended,
  tseslint.configs.strictTypeChecked,
  tseslint.configs.stylisticTypeChecked,
  {
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    rules: {
      curly: ['error', 'multi-line'],  // a one-line `if` needs no braces
      'default-case': 'error',
      eqeqeq: ['error', 'always', {null: 'ignore'}],
      'func-style': ['error', 'declaration', {allowArrowFunctions: true}],
      'guard-for-in': 'error',
      'no-cond-assign': ['error', 'always'],
      'no-extend-native': 'error',
      'no-new-wrappers': 'error',
      'no-object-constructor': 'error',
      'no-var': 'error',
      'one-var': ['error', 'never'],
      'prefer-const': 'error',
      'use-isnan': 'error',
      // the skill reads dict-style objects with brackets, as Google's guide asks
      '@typescript-eslint/dot-notation': 'off',
      'no-use-before-define': 'off',
      '@typescript-eslint/no-use-before-define': 'error',
      '@typescript-eslint/array-type': ['error', {default: 'array-simple'}],
      '@typescript-eslint/consistent-type-assertions': [
        'error',
        {assertionStyle: 'as', objectLiteralTypeAssertions: 'never'},
      ],
      '@typescript-eslint/consistent-type-imports': 'error',
      '@typescript-eslint/no-deprecated': 'error',
      '@typescript-eslint/return-await': ['error', 'in-try-catch'],
      '@typescript-eslint/switch-exhaustiveness-check': 'error',
    },
  },
);
