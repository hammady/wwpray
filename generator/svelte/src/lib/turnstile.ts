// Optional Cloudflare Turnstile CAPTCHA, enabled by setting PUBLIC_TURNSTILE_SITE_KEY.
// A namespace import, so that the build also works when the variable is not set
import * as publicEnv from '$env/static/public';

export const TURNSTILE_SITE_KEY: string =
	(publicEnv as Record<string, string | undefined>).PUBLIC_TURNSTILE_SITE_KEY ?? '';

interface ITurnstile {
	render: (element: HTMLElement, options: { sitekey: string; action: string }) => string;
	getResponse: (widgetId: string) => string | undefined;
	remove: (widgetId: string) => void;
}

let loading: Promise<ITurnstile> | undefined;

// adds the script once, or again if the last attempt failed
const loadTurnstile = () =>
	(loading ??= new Promise<ITurnstile>((resolve, reject) => {
		const script = document.createElement('script');
		script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
		script.onload = () => resolve((window as unknown as { turnstile: ITurnstile }).turnstile);
		script.onerror = (error) => {
			loading = undefined;
			reject(error);
		};
		document.head.appendChild(script);
	}));

export const renderTurnstile = async (element: HTMLElement) => {
	const turnstile = await loadTurnstile();
	const widgetId = turnstile.render(element, {
		sitekey: TURNSTILE_SITE_KEY,
		// the subscriber Lambda rejects tokens with any other action
		action: 'signup'
	});
	return {
		getToken: () => turnstile.getResponse(widgetId),
		remove: () => turnstile.remove(widgetId)
	};
};
