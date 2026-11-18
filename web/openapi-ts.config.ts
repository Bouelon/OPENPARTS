import { defineConfig } from '@hey-api/openapi-ts';

// Types TypeScript générés depuis le contrat de l'API (spec/openapi.json).
// Régénérer avec « npm run api:types » après « make openapi ».
export default defineConfig({
  input: '../spec/openapi.json',
  output: { path: 'src/app/api/generated', clean: true },
  plugins: ['@hey-api/typescript'],
});
