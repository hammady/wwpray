// @vitest-environment jsdom
import fs from 'fs';
import path from 'path';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, fireEvent } from '@testing-library/svelte';
import { tick } from 'svelte';
import { get } from 'svelte/store';
import { masjid } from './setup';

const mocks = vi.hoisted(() => ({
	goto: vi.fn(),
	subscribe: vi.fn(),
	renderTurnstile: vi.fn(),
	siteKey: '',
	path: '/'
}));

vi.mock('$app/environment', () => ({ browser: true }));
vi.mock('$app/navigation', () => ({ goto: mocks.goto }));
vi.mock('$app/stores', async () => {
	const { readable } = await import('svelte/store');
	return { page: { subscribe: (run: never) => readable({ url: new URL(mocks.path, 'https://x') }).subscribe(run) } };
});
vi.mock('$env/dynamic/public', () => ({ env: {} }));
vi.mock('../src/lib/service', () => ({ subscribeToMasjid: mocks.subscribe }));
vi.mock('../src/lib/turnstile', () => ({
	get TURNSTILE_SITE_KEY() {
		return mocks.siteKey;
	},
	renderTurnstile: mocks.renderTurnstile
}));
// the map has its own tests
vi.mock('leaflet', () => ({ default: undefined, map: () => ({}) }));

import { filteredMasjids, masjids } from '../src/lib/stores/masjids';
import { locating, sortBy, userLocation } from '../src/lib/stores/location';
import { toasts } from '../src/lib/stores/toast';
import { ESortBy } from '../src/lib/constants';
import SubscribeForm from '../src/lib/components/app/SubscribeForm.svelte';
import Layout from '../src/routes/+layout.svelte';
import Prayers from '../src/routes/+page.svelte';
import Jumas from '../src/routes/jumas/+page.svelte';
import Masjids from '../src/routes/masjids/+page.svelte';
import { load, prerender } from '../src/routes/+layout';

// the generator writes this file just before building the site
const dataFile = path.resolve(__dirname, '../src/routes/notified.json');
const hadDataFile = fs.existsSync(dataFile);

beforeAll(() => {
	// listed out of name order, as the scraper's internal names can be
	const masjids = { m1: masjid({ display_name: 'Zed Masjid' }), m0: masjid() };
	if (!hadDataFile) fs.writeFileSync(dataFile, JSON.stringify({ masjids }));
});
afterAll(() => {
	if (!hadDataFile) fs.rmSync(dataFile);
});

beforeEach(() => {
	vi.useFakeTimers();
	// a Tuesday, 12:00 UTC
	vi.setSystemTime(new Date('2026-12-08T12:00:00Z'));
	vi.spyOn(console, 'warn').mockImplementation(() => {});
	vi.spyOn(console, 'error').mockImplementation(() => {});
	mocks.siteKey = '';
	mocks.path = '/';
	mocks.goto.mockReset();
	mocks.subscribe.mockReset();
	mocks.renderTurnstile.mockReset();
	toasts.set([]);
	userLocation.set(null);
	sortBy.set(ESortBy.Time);
	locating.set(false);
});

afterEach(() => {
	cleanup();
	vi.useRealTimers();
	vi.restoreAllMocks();
});

const data = () => {
	const list: [string, ReturnType<typeof masjid>][] = [['m0', masjid({ latitude: undefined })]];
	return { masjids: list, filteredMasjids: list, message: 'Check your email' };
};

describe('SubscribeForm', () => {
	const setup = () => {
		const sideInputElement = document.createElement('input');
		sideInputElement.type = 'checkbox';
		sideInputElement.checked = true;
		const { container } = render(SubscribeForm, { sideInputElement });
		const form = container.querySelector('form') as HTMLFormElement;
		const email = container.querySelector('input[name=email]') as HTMLInputElement;
		return { container, form, email, sideInputElement };
	};

	it('asks for an address', async () => {
		const { form } = setup();
		await fireEvent.submit(form);
		expect(get(toasts)[0].message).toBe('Please enter a valid email');
		expect(mocks.subscribe).not.toHaveBeenCalled();
	});

	it('subscribes, clears the form and closes the panel', async () => {
		const { form, email, sideInputElement } = setup();
		email.value = 'a@b.com';
		await fireEvent.submit(form);
		expect(mocks.subscribe).toHaveBeenCalledWith({ email: 'a@b.com', turnstileToken: undefined });
		expect(email.value).toBe('');
		expect(sideInputElement.checked).toBe(false);
	});

	it('waits for the CAPTCHA and uses each token once', async () => {
		mocks.siteKey = 'key';
		const widget = { getToken: vi.fn(), remove: vi.fn() };
		mocks.renderTurnstile.mockResolvedValue(widget);
		const { form, email } = setup();
		await tick();
		expect(mocks.renderTurnstile).not.toHaveBeenCalled();
		await fireEvent.focus(email);
		await fireEvent.input(email);
		expect(mocks.renderTurnstile).toHaveBeenCalledTimes(1);
		email.value = 'a@b.com';
		await fireEvent.submit(form);
		expect(get(toasts)[0].message).toBe('Please complete the human verification');
		widget.getToken.mockReturnValue('token');
		await fireEvent.submit(form);
		expect(mocks.subscribe).toHaveBeenCalledWith({ email: 'a@b.com', turnstileToken: 'token' });
		expect(widget.remove).toHaveBeenCalled();
	});

	it('says so if the CAPTCHA cannot load', async () => {
		mocks.siteKey = 'key';
		mocks.renderTurnstile.mockRejectedValue(new Error('blocked'));
		const { email } = setup();
		await fireEvent.focus(email);
		await vi.advanceTimersByTimeAsync(0);
		expect(get(toasts)[0].message).toContain('Could not load the human verification');
		// and tries again next time
		await fireEvent.focus(email);
		expect(mocks.renderTurnstile).toHaveBeenCalledTimes(2);
	});

	it('removes the CAPTCHA when the panel closes, even while it is loading', async () => {
		mocks.siteKey = 'key';
		const widget = { getToken: vi.fn(), remove: vi.fn() };
		let loaded: (value: typeof widget) => void = () => {};
		mocks.renderTurnstile.mockReturnValueOnce(new Promise((resolve) => (loaded = resolve)));
		mocks.renderTurnstile.mockResolvedValue(widget);
		const { email, sideInputElement } = setup();
		await tick();
		const toggle = async (open: boolean) => {
			sideInputElement.checked = open;
			await fireEvent.change(sideInputElement);
		};
		await fireEvent.focus(email);
		await toggle(false);
		loaded(widget);
		await vi.advanceTimersByTimeAsync(0);
		expect(widget.remove).toHaveBeenCalledTimes(1);
		await toggle(true);
		await fireEvent.focus(email);
		await vi.advanceTimersByTimeAsync(0);
		await toggle(false);
		expect(widget.remove).toHaveBeenCalledTimes(2);
	});
});

describe('pages', () => {
	it('lays out the site around the page', () => {
		const { container } = render(Layout, { data: data() });
		expect(container.querySelector('h1')?.textContent).toBe('Where & When to Pray');
		expect(container.textContent).toContain('Check your email');
		expect(get(masjids)).toHaveLength(1);
		expect(get(filteredMasjids)).toHaveLength(1);
		expect(mocks.goto).not.toHaveBeenCalled();
	});

	it('opens and closes the about text', async () => {
		const { container, getByRole } = render(Layout, { data: data() });
		const about = container.querySelector('#about') as HTMLElement;
		const button = getByRole('button', { name: 'About us' });
		expect(about.hidden).toBe(true);
		await fireEvent.click(button);
		expect(about.hidden).toBe(false);
		expect(button.getAttribute('aria-expanded')).toBe('true');
		await fireEvent.click(button);
		expect(about.hidden).toBe(true);
		await fireEvent.click(button);
		await fireEvent.click(getByRole('button', { name: 'Close about us' }));
		expect(about.hidden).toBe(true);
	});

	it('shows toasts', async () => {
		const { container } = render(Layout, { data: { ...data(), message: null } });
		toasts.set([{ type: 'alert-error' as never, message: 'Oh no', id: 1 }]);
		await tick();
		expect(container.querySelector('ul li .alert-error')?.textContent).toContain('Oh no');
	});

	it('opens on the jumas on Friday morning, unless already there', () => {
		vi.setSystemTime(new Date('2026-12-11T12:00:00Z'));
		render(Layout, { data: data() });
		expect(mocks.goto).toHaveBeenCalledWith('/jumas');
		cleanup();
		mocks.goto.mockReset();
		mocks.path = '/jumas';
		render(Layout, { data: data() });
		expect(mocks.goto).not.toHaveBeenCalled();
	});

	it('lists a table per prayer, next one first', async () => {
		const second = masjid({ display_name: 'Old Masjid', last_updated: '2026-01-01T00:00:00' });
		second.iqamas.zuhr.changed_on = '2026-12-08';
		filteredMasjids.set([['m0', masjid()], ['m1', second]]);
		const { container } = render(Prayers);
		await tick();
		const headings = [...container.querySelectorAll('h2')].map((h) => h.textContent?.replace(/\s+/g, ' ').trim());
		expect(headings).toEqual(['zuhr ☀️ (Next)', 'asr 🌤️', 'maghrib 🌇', 'isha 🌙', 'fajr 🌄']);
		expect(container.querySelector('tbody')?.textContent).toContain('in 6h 0m');
		expect(container.querySelector('tbody tr.opacity-40')?.textContent).toContain('Old Masjid');
		await fireEvent.click(container.querySelector('tbody tr') as HTMLElement);
		expect(mocks.goto).toHaveBeenCalledWith('/masjids#masjid_m0');
	});

	it('requests location, displays distances, and toggles sort order on the prayers page', async () => {
		const farEarly = masjid({ display_name: 'Far Early', latitude: 43.7, longitude: -79.7 });
		const nearLate = masjid({ display_name: 'Near Late', latitude: 43.505, longitude: -79.7 });
		nearLate.iqamas.zuhr = { time: '2:00 PM', seconds_since_midnight_utc: 68400 };
		const noCoords = masjid({ display_name: 'No Coords', latitude: undefined, longitude: undefined });
		noCoords.iqamas.zuhr = { time: '3:00 PM', seconds_since_midnight_utc: 72000 };

		filteredMasjids.set([
			['far', farEarly],
			['near', nearLate],
			['none', noCoords]
		]);

		Object.defineProperty(navigator, 'geolocation', {
			configurable: true,
			value: {
				getCurrentPosition: (ok: (pos: { coords: { latitude: number; longitude: number } }) => void) =>
					ok({ coords: { latitude: 43.5, longitude: -79.7 } })
			}
		});

		const { container } = render(Prayers);
		await tick();

		// Default is sorted by time, no Distance column yet
		expect(container.querySelector('thead')?.textContent).not.toContain('Distance');
		const firstTableNames = () =>
			[...container.querySelectorAll('tbody')[0].querySelectorAll('tr td:first-child')].map((td) =>
				td.textContent?.trim()
			);
		expect(firstTableNames()).toEqual(['Far Early', 'Near Late', 'No Coords']);

		// Click "Sort by distance"
		const sortBtn = () => container.querySelector('button') as HTMLButtonElement;
		expect(sortBtn().textContent?.trim()).toBe('Sort by distance');
		await fireEvent.click(sortBtn());
		await tick();

		expect(container.querySelector('thead')?.textContent).toContain('Distance');
		expect(firstTableNames()).toEqual(['Near Late', 'Far Early', 'No Coords']);
		const firstTableDistances = [...container.querySelectorAll('tbody')[0].querySelectorAll('tr td:nth-child(2)')].map(
			(td) => td.textContent?.trim()
		);
		expect(firstTableDistances).toEqual(['556 m', '22.2 km', '—']);
		expect(sortBtn().textContent?.trim()).toBe('Sort by time');

		// Toggle back to "Sort by time"; Distance column remains visible
		await fireEvent.click(sortBtn());
		await tick();
		expect(firstTableNames()).toEqual(['Far Early', 'Near Late', 'No Coords']);
		expect(container.querySelector('thead')?.textContent).toContain('Distance');
		expect(sortBtn().textContent?.trim()).toBe('Sort by distance');
	});

	it('renders the jumas and masjids pages', () => {
		filteredMasjids.set([['m0', masjid()]]);
		expect(render(Jumas).container.textContent).toContain('Second Prayer');
		expect(render(Masjids).container.textContent).toContain('1 Main St');
	});

	it('loads the data, filtered by the address bar', async () => {
		window.history.pushState({}, '', '/?search=nowhere&message=Hello');
		const loaded = await load({} as never);
		expect(prerender).toBe(true);
		expect(loaded).toMatchObject({ message: 'Hello', filteredMasjids: [] });
		expect((loaded as { masjids: unknown[] }).masjids.length).toBeGreaterThan(0);
	});

	it('lists the masjids A to Z by display name', async () => {
		window.history.pushState({}, '', '/');
		const loaded = (await load({} as never)) as Record<
			'masjids' | 'filteredMasjids',
			[string, { display_name: string }][]
		>;
		for (const list of [loaded.masjids, loaded.filteredMasjids]) {
			const names = list.map(([, m]) => m.display_name);
			expect(names.length).toBeGreaterThan(1);
			expect(names).toEqual([...names].sort((a, b) => a.localeCompare(b, 'en', { ignorePunctuation: true })));
		}
	});
});
