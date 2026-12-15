// Lint config for the inline scripts of index.html (extracted to build/app.js by tests/extract.py).
// Written without plugins so it runs on a bare `eslint` install.
const browser = {};
for (const k of Object.getOwnPropertyNames(globalThis)) browser[k] = 'readonly';
for (const k of ['window', 'document', 'navigator', 'localStorage', 'sessionStorage', 'indexedDB', 'location',
  'history', 'getComputedStyle', 'matchMedia', 'Image', 'FileReader', 'Blob', 'File', 'DataTransfer',
  'ClipboardItem', 'Event', 'KeyboardEvent', 'HTMLElement', 'Node', 'IDBKeyRange', 'createImageBitmap',
  'showDirectoryPicker', 'MutationObserver', 'ResizeObserver', 'IntersectionObserver', 'innerWidth', 'innerHeight',
  'scrollY', 'scrollX', 'devicePixelRatio', 'open', 'print', 'DOMParser', 'XMLSerializer', 'CSS', 'Tesseract',
  'alert', 'confirm', 'prompt', 'requestAnimationFrame', 'cancelAnimationFrame']) browser[k] = 'readonly';

export default [{
  files: ['build/**/*.js'],
  languageOptions: { ecmaVersion: 2022, sourceType: 'script', globals: browser },
  rules: {
    'no-undef': 'error', 'no-unused-vars': ['error', { args: 'none', caughtErrors: 'none' }],
    'no-redeclare': 'error', 'no-dupe-keys': 'error', 'no-dupe-args': 'error', 'no-duplicate-case': 'error',
    'no-unreachable': 'error', 'no-func-assign': 'error', 'no-cond-assign': ['error', 'except-parens'],
    'no-self-assign': 'error', 'no-self-compare': 'error', 'use-isnan': 'error', 'valid-typeof': 'error',
    'no-loss-of-precision': 'error', 'no-constant-condition': ['error', { checkLoops: false }],
    'no-unsafe-finally': 'error', 'no-sparse-arrays': 'error', 'no-unexpected-multiline': 'error',
    'no-fallthrough': 'error', 'no-useless-escape': 'error', 'no-eval': 'error', 'no-implied-eval': 'error',
    'no-new-func': 'error',
    // short callback names (e, x, r, d …) may repeat in nested callbacks; any other shadowing is an error
    'no-shadow': ['error', { builtinGlobals: false, allow: ['e', 'x', 'r', 'd', 'q', 'n', 't', 'pp'] }],
  },
}];
