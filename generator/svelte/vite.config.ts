import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vitest/config';
import svg from '@poppanator/sveltekit-svg';

export default defineConfig({
	plugins: [sveltekit(), svg()],
	// component tests need Svelte's browser build, where onMount runs
	resolve: process.env.VITEST ? { conditions: ['browser'] } : undefined,
	test: {
		include: ['tests/**/*.{test,spec}.{js,ts}'],
		coverage: {
			provider: 'v8',
			all: true,
			include: ['src/**/*.{ts,svelte}'],
			exclude: ['src/**/*.d.ts', 'src/lib/types.ts'],
			reporter: ['text', 'json-summary', 'html'],
			reportsDirectory: '../../coverage/svelte',
			lines: 95,
			statements: 95,
			functions: 95,
			branches: 80
		}
	}
});
