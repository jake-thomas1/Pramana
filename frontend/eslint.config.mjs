import coreWebVitals from 'eslint-config-next/core-web-vitals'

const config = [
  { ignores: ['.next/**', 'next-env.d.ts', 'marketing-site/**'] },
  ...coreWebVitals,
  {
    // Saved settings can only be read after the page loads, which this rule reports as an error
    rules: { 'react-hooks/set-state-in-effect': 'off' },
  },
]

export default config
