// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';

const env = vi.hoisted(() => ({}) as Record<string, string>);
vi.mock('$env/dynamic/public', () => ({ env }));
vi.mock('$env/static/public', () => ({
	PUBLIC_SUBSCRIPTIONS_BASE_URL: 'https://subscribe.example',
	PUBLIC_FEEDBACK_EMAIL: 'feedback@example.com',
	PUBLIC_TURNSTILE_SITE_KEY: 'site-key'
}));

import { subscribeToMasjid } from '../src/lib/service';
import { MASJIDBOX_SUGGEST_URL, openMasjidboxSuggest } from '../src/lib/masjidbox';
import { TURNSTILE_SITE_KEY, renderTurnstile } from '../src/lib/turnstile';
import { toast, toasts } from '../src/lib/stores/toast';
import { locating, requestSortByDistance, sortBy, userLocation } from '../src/lib/stores/location';
import { clock } from '../src/lib/stores/clock';
import { EAlertType, ESortBy, TOAST_TIMEOUT } from '../src/lib/constants';
import * as utils from '../src/lib/utils';
import { masjid, PRAYERS } from './setup';

beforeEach(() => {
	vi.useFakeTimers();
	// a Tuesday, 12:00 UTC
	vi.setSystemTime(new Date('2026-12-08T12:00:00Z'));
	userLocation.set(null);
	sortBy.set(ESortBy.Time);
	locating.set(false);
	toasts.set([]);
});

afterEach(() => {
	vi.runOnlyPendingTimers();
	vi.useRealTimers();
	vi.unstubAllGlobals();
	vi.restoreAllMocks();
});

describe('subscribeToMasjid', () => {
	const answer = (ok: boolean, body: unknown) => {
		const fetch = vi.fn().mockResolvedValue({ ok, json: async () => body });
		vi.stubGlobal('fetch', fetch);
		return fetch;
	};

	it('posts the address and token, and shows the answer', async () => {
		const fetch = answer(true, { message: 'Check your email' });
		await subscribeToMasjid({ email: 'a@b.com', turnstileToken: 'token' });
		expect(String(fetch.mock.calls[0][0])).toBe(
			'https://subscribe.example/?email=a%40b.com&turnstile_token=token'
		);
		expect(get(toasts)[0]).toMatchObject({ type: EAlertType.Success, message: 'Check your email' });
	});

	it('shows errors, with a fallback message', async () => {
		answer(false, { message: 'Too many' });
		await subscribeToMasjid({ email: 'a@b.com' });
		expect(get(toasts)[0]).toMatchObject({ type: EAlertType.Error, message: 'Too many' });
		answer(false, {});
		await subscribeToMasjid({ email: 'a@b.com' });
		expect(get(toasts)[0].message).toBe('An error occurred');
	});
});

describe('toasts', () => {
	it('adds each kind and removes it after a while', () => {
		const kinds = [toast, toast.info, toast.success, toast.error, toast.warn];
		kinds.forEach((show, i) => {
			vi.advanceTimersByTime(1);
			show(`${i}`);
		});
		expect(get(toasts).map((t) => t.type)).toEqual([
			EAlertType.Warning,
			EAlertType.Error,
			EAlertType.Success,
			EAlertType.Info,
			EAlertType.Info
		]);
		vi.advanceTimersByTime(TOAST_TIMEOUT * 2);
		expect(get(toasts)).toEqual([]);
	});
});

describe('clock', () => {
	it('ticks every second while someone listens', () => {
		const seen: number[] = [];
		const stop = clock.subscribe((now) => seen.push(now));
		vi.advanceTimersByTime(2000);
		stop();
		vi.advanceTimersByTime(2000);
		expect(new Set(seen).size).toBe(3);
	});
});

describe('openMasjidboxSuggest', () => {
	const click = () => ({ preventDefault: vi.fn() }) as unknown as MouseEvent;
	const tabStub = () => ({ opener: {}, location: { href: '' } });

	it('follows the plain link without a key', async () => {
		delete env.PUBLIC_MASJIDBOX_PUBLISHABLE_KEY;
		const event = click();
		await openMasjidboxSuggest(event);
		expect(event.preventDefault).not.toHaveBeenCalled();
	});

	it('opens the credited link Masjidbox issues', async () => {
		env.PUBLIC_MASJIDBOX_PUBLISHABLE_KEY = 'pk';
		const tab = tabStub();
		vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window);
		const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ url: 'https://credited' }) });
		vi.stubGlobal('fetch', fetch);
		await openMasjidboxSuggest(click());
		expect(fetch.mock.calls[0][1]).toEqual({ headers: { Authorization: 'Bearer pk' } });
		expect(tab.location.href).toBe('https://credited');
		expect(tab.opener).toBeNull();
	});

	it('falls back to the plain page when the request fails', async () => {
		env.PUBLIC_MASJIDBOX_PUBLISHABLE_KEY = 'pk';
		const tab = tabStub();
		vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window);
		vi.spyOn(console, 'error').mockImplementation(() => {});
		const answers = [
			vi.fn().mockRejectedValue(new Error('offline')),
			vi.fn().mockResolvedValue({ ok: false }),
			vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) })
		];
		for (const fetch of answers) {
			vi.stubGlobal('fetch', fetch);
			tab.location.href = '';
			await openMasjidboxSuggest(click());
			expect(tab.location.href).toBe(MASJIDBOX_SUGGEST_URL);
		}
	});

	it('uses this tab if the new one was blocked', async () => {
		env.PUBLIC_MASJIDBOX_PUBLISHABLE_KEY = 'pk';
		vi.spyOn(window, 'open').mockReturnValue(null);
		vi.stubGlobal('location', { href: '' });
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false }));
		await openMasjidboxSuggest(click());
		expect(window.location.href).toBe(MASJIDBOX_SUGGEST_URL);
	});
});

describe('renderTurnstile', () => {
	it('loads the widget and exposes its token', async () => {
		const api = { render: vi.fn(() => 'w1'), getResponse: vi.fn(() => 'token'), remove: vi.fn() };
		const element = document.createElement('div');
		const pending = renderTurnstile(element);
		const script = document.head.querySelector('script') as HTMLScriptElement;
		expect(script.src).toContain('challenges.cloudflare.com');
		(window as unknown as { turnstile: typeof api }).turnstile = api;
		script.onload?.(new Event('load'));
		const widget = await pending;
		expect(api.render).toHaveBeenCalledWith(element, { sitekey: TURNSTILE_SITE_KEY, action: 'signup' });
		expect(widget.getToken()).toBe('token');
		widget.remove();
		expect(api.remove).toHaveBeenCalledWith('w1');
		await renderTurnstile(element);
		expect(document.head.querySelectorAll('script')).toHaveLength(1);
	});
});

describe('loading the Turnstile script', () => {
	it('is tried again after a failure', async () => {
		vi.resetModules();
		document.head.innerHTML = '';
		const { renderTurnstile: render } = await import('../src/lib/turnstile');
		const element = document.createElement('div');
		const first = render(element);
		document.head.querySelector('script')?.onerror?.(new Event('error'));
		await expect(first).rejects.toBeDefined();
		void render(element);
		expect(document.head.querySelectorAll('script')).toHaveLength(2);
	});
});

describe('utils', () => {
	const list = (): [string, ReturnType<typeof masjid>][] => [['m', masjid()]];

	it('builds the feedback link', () => {
		expect(utils.getFeedbackMailtoLink()).toContain('mailto:feedback@example.com?subject=WWPray');
	});

	it('describes dates', () => {
		expect(utils.convertToRelativeTime('2026-12-08T11:00:00')).toBe('an hour ago');
		expect(utils.convertToCalendarTime(undefined)).toBeNull();
		expect(utils.convertToCalendarTime('2026-12-08')).toBe('Today');
		expect(utils.isToday('2026-12-08')).toBe(true);
		expect(utils.isYesterday('2026-12-07')).toBe(true);
		expect(utils.isOlderThanAWeek('2026-11-30')).toBe(true);
		expect(utils.getFormattedDate(utils.getCurrentLocalDateTime())).toBe('08 Dec 2026');
		expect(utils.getDayNameFromDate(utils.getCurrentLocalDateTime())).toBe('Tuesday');
		expect(utils.getCurrentUTCDateSeconds()).toBe(43200);
	});

	it('says how far away an iqama is', () => {
		const label = (seconds: number | null) => utils.getIqamaRelativeTime(seconds)?.label ?? null;
		expect(label(null)).toBeNull();
		expect(label(43200 + 3660)).toBe('in 1h 1m');
		expect(label(43200 + 65)).toBe('in 1m 5s');
		expect(label(43200 - 3660)).toBe('1h 1m ago');
		expect(label(43200 - 65)).toBe('1m 5s ago');
	});

	it('finds and orders the next prayers', () => {
		const masjids = list();
		expect(utils.getNextPrayerForMasjid(masjids[0][1]).name).toBe('zuhr');
		expect(utils.findMasjidWithLeastNextPrayer(masjids).nextPrayer.name).toBe('zuhr');
		expect(utils.getSortedPrayers(masjids)).toEqual(['zuhr', 'asr', 'maghrib', 'isha', 'fajr']);
		expect(utils.getCurrentPrayer(masjids)).toBe('fajr');
		expect(utils.getSortedPrayers([])).toEqual([]);
		expect(utils.getNextPrayerForMasjids([])).toBeUndefined();
		expect(utils.getTimeRemainingForNextPrayer([])).toBeNull();
		expect(utils.isNextIqama(masjids, 'm', 'zuhr')).toBe(true);
	});

	it('copes with prayers it cannot place', () => {
		const errors = vi.spyOn(console, 'error').mockImplementation(() => {});
		expect(utils.getNextPrayerForMasjid({ iqamas: {} }).name).toBe(PRAYERS[0]);
		expect(utils.isNextIqama([], 'missing', 'fajr')).toBe(false);
		expect(errors).toHaveBeenCalledTimes(2);
	});

	it('suggests the jumas on Friday morning only', () => {
		const masjids = list();
		expect(utils.shouldDefaultToJumas(masjids)).toBe(false);
		vi.setSystemTime(new Date('2026-12-11T12:00:00Z'));
		expect(utils.shouldDefaultToJumas(masjids)).toBe(true);
	});

	it('sorts and searches masjids', () => {
		const later = masjid({ display_name: 'Later', address: '9 Far Rd' });
		later.iqamas.fajr = { time: '', seconds_since_midnight_utc: 99999 };
		const none = masjid({ display_name: 'None', iqamas: {} });
		const unparsed = masjid({ display_name: 'Unparsed' });
		unparsed.iqamas.fajr = { time: '', seconds_since_midnight_utc: null };
		const masjids: [string, typeof later][] = [['none', none], ['later', later], ['now', masjid()], ['x', unparsed]];
		expect(utils.sortMasjidsForPrayer(masjids, 'fajr').map(([id]) => id)).toEqual(['x', 'now', 'later', 'none']);
		expect(utils.getFilteredMasjids(' far ', masjids).map(([id]) => id)).toEqual(['later']);
		expect(utils.getFilteredMasjids(undefined as unknown as string, masjids)).toHaveLength(4);
		expect(utils.getMasjidRoute('m')).toBe('/masjids#masjid_m');
	});

	it('lists a provider\'s links only when there is one', () => {
		expect(utils.getAttributionLinks(undefined)).toEqual([]);
	});

	it('calculates, formats and sorts by straight-line distance', () => {
		const user = { latitude: 43.5, longitude: -79.7 };
		expect(utils.getDistanceKm(null, { latitude: 43.5, longitude: -79.7 })).toBeNull();
		expect(utils.getDistanceKm(user, { latitude: undefined, longitude: -79.7 })).toBeNull();
		expect(utils.getDistanceKm(user, { latitude: 43.5, longitude: -79.7 })).toBe(0);

		const km = utils.getDistanceKm(user, { latitude: 43.586899, longitude: -79.675926 });
		expect(km).not.toBeNull();
		expect(km as number).toBeGreaterThan(9.5);
		expect(km as number).toBeLessThan(10.5);

		expect(utils.formatDistance(null)).toBeNull();
		expect(utils.formatDistance(0.456)).toBe('456 m');
		expect(utils.formatDistance(2.34)).toBe('2.3 km');

		const far = masjid({ display_name: 'Far', latitude: 43.7, longitude: -79.7 });
		const near = masjid({ display_name: 'Near', latitude: 43.51, longitude: -79.7 });
		const noCoords = masjid({ display_name: 'No Coords', latitude: undefined, longitude: undefined });
		const list: [string, typeof far][] = [
			['far', far],
			['none1', noCoords],
			['near', near],
			['none2', noCoords]
		];

		expect(utils.sortMasjidsByDistance(list, null).map(([id]) => id)).toEqual([
			'far',
			'none1',
			'near',
			'none2'
		]);
		expect(utils.sortMasjidsByDistance(list, user).map(([id]) => id)).toEqual([
			'near',
			'far',
			'none1',
			'none2'
		]);
	});
});

describe('location store', () => {
	const setGeolocation = (getCurrentPosition?: (ok: (p: { coords: { latitude: number; longitude: number } }) => void, err: () => void) => void) =>
		Object.defineProperty(navigator, 'geolocation', {
			configurable: true,
			value: getCurrentPosition && { getCurrentPosition }
		});

	it('errors when geolocation is unavailable', async () => {
		setGeolocation(undefined);
		expect(await requestSortByDistance()).toBe(false);
		expect(get(sortBy)).toBe(ESortBy.Time);
		expect(get(toasts)[0]).toMatchObject({ type: EAlertType.Error });
	});

	it('requests position once and reuses cached location afterwards', async () => {
		const getCurrentPosition = vi.fn((ok) => ok({ coords: { latitude: 43.5, longitude: -79.7 } }));
		setGeolocation(getCurrentPosition);
		expect(await requestSortByDistance()).toBe(true);
		expect(get(userLocation)).toEqual({ latitude: 43.5, longitude: -79.7 });
		expect(get(sortBy)).toBe(ESortBy.Distance);

		sortBy.set(ESortBy.Time);
		expect(await requestSortByDistance()).toBe(true);
		expect(getCurrentPosition).toHaveBeenCalledTimes(1);
		expect(get(sortBy)).toBe(ESortBy.Distance);
	});

	it('shows an error toast when location access is denied', async () => {
		setGeolocation((_ok, err) => err());
		expect(await requestSortByDistance()).toBe(false);
		expect(get(userLocation)).toBeNull();
		expect(get(sortBy)).toBe(ESortBy.Time);
		expect(get(toasts)[0]).toMatchObject({ type: EAlertType.Error });
	});
});
