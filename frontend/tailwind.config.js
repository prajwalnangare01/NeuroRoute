/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        'canvas-bg': '#F8FAFC',
        'surface-subtle': '#F1F5F9',
        'surface-card': '#FFFFFF',
        'border-subtle': '#E2E8F0',
        'border-strong': '#CBD5E1',
        'text-heading': '#0F172A',
        'text-body': '#334155',
        'text-muted': '#64748B',
        primary: '#006194',
        'primary-container': '#007bb9',
        'primary-sky': '#0284C7',
        'accent-teal': '#0891B2',
        'state-verified': '#059669',
        'state-risk': '#D97706',
        'state-breach': '#E11D48',
      },
      fontFamily: {
        sans: ['Quicksand', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
    },
  },
  plugins: [],
}
