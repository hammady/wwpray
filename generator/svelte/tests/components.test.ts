// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, fireEvent } from '@testing-library/svelte';
import { tick } from 'svelte';
import { get } from 'svelte/store';
import { filteredMasjids, masjids } from '../src/lib/stores/masjids';
import { locating, sortBy, userLocation } from '../src/lib/stores/location';
import Attribution from '../src/lib/components/app/Attribution.svelte';
import DurationCounter from '../src/lib/components/app/DurationCounter.svelte';
import GroupByTabs from '../src/lib/components/app/GroupByTabs.svelte';
import JumasList from '../src/lib/components/app/JumasList.svelte';
import MasjidLastUpdated from '../src/lib/components/app/MasjidLastUpdated.svelte';
import MasjidsList from '../src/lib/components/app/MasjidsList.svelte';
import PrayerTimeChanged from '../src/lib/components/app/PrayerTimeChanged.svelte';
import SubscribeButton from '../src/lib/components/app/SubscribeButton.svelte';
import SummaryCard from '../src/lib/components/app/SummaryCard.svelte';
import Alert from '../src/lib/components/uikit/Alert.svelte';
import Divider from '../src/lib/components/uikit/Divider.svelte';
import Navbar from '../src/lib/components/uikit/Navbar.svelte';
import SideOver from '../src/lib/components/uikit/SideOver.svelte';
import SortToggle from '../src/lib/components/app/SortToggle.svelte';
import Spacer from '../src/lib/components/uikit/Spacer.svelte';
import Toast from '../src/lib/components/uikit/Toast.svelte';
import { EAlertType, EGroupBy, ESortBy } from '../src/lib/constants';
import { masjid } from './setup';

vi.mock('$app/environment', () => ({ browser: true }));

// a Tuesday, 12:00 UTC
const NOW = new Date('2026-12-08T12:00:00Z');

beforeEach(() => {
	vi.useFakeTimers();
	vi.setSystemTime(NOW);
	userLocation.set(null);
	sortBy.set(ESortBy.Time);
	locating.set(false);
});

afterEach(() => {
	cleanup();
	vi.useRealTimers();
});

const show = (entries: ReturnType<typeof masjid>[]) => {
	const list = entries.map((m, i): [string, typeof m] => [`m${i}`, m]);
	masjids.set(list);
	filteredMasjids.set(list);
};

describe('Attribution', () => {
	it('shows each link a data provider requires', () => {
		const attribution = { text: 'By X', url: 'https://x', report_url: 'https://r', claim_url: 'https://c' };
		const { container } = render(Attribution, { attribution });
		expect([...container.querySelectorAll('a')].map((a) => a.textContent)).toEqual([
			'By X',
			'Report an error',
			'Claim this masjid'
		]);
	});

	it('shows nothing without a provider', () => {
		const { container } = render(Attribution, { attribution: undefined });
		expect(container.querySelector('p')).toBeNull();
	});
});

describe('MasjidsList', () => {
	it('lists times, marking the next prayer and recent changes', async () => {
		const first = masjid({
			attribution: { text: 'By X', url: 'https://x', report_url: 'https://r' }
		});
		first.iqamas.zuhr.changed_on = '2026-12-08';
		show([first, masjid({ display_name: 'Old Masjid', last_updated: '2026-01-01T00:00:00', latitude: undefined })]);
		const { container } = render(MasjidsList);
		await tick();

		expect([...container.querySelectorAll('h2')].map((h) => h.textContent?.trim())).toEqual([
			'Test Masjid',
			'Old Masjid'
		]);
		const nextRow = [...container.querySelectorAll('tbody tr')].find((tr) => tr.textContent?.includes('(Next)'));
		expect(nextRow?.textContent).toContain('1:00 PM');
		expect(nextRow?.textContent).toContain('in 6h 0m');
		expect(container.textContent).toContain('Today');
		expect(container.querySelectorAll('tbody')[1].className).toContain('opacity-40');
		// directions only where the location is known
		expect(container.querySelectorAll('a[href^="https://maps.apple.com"]')).toHaveLength(1);
		expect(container.querySelectorAll('.divider')).toHaveLength(1);
	});

	it('shows distances and sorts by distance when location is set', async () => {
		show([
			masjid({ display_name: 'Far Masjid', latitude: 43.7, longitude: -79.7 }),
			masjid({ display_name: 'Near Masjid', latitude: 43.505, longitude: -79.7 })
		]);
		const { container } = render(MasjidsList);
		expect(container.textContent).not.toContain('away');

		userLocation.set({ latitude: 43.5, longitude: -79.7 });
		sortBy.set(ESortBy.Distance);
		await tick();

		expect([...container.querySelectorAll('h2')].map((h) => h.textContent?.trim())).toEqual([
			'Near Masjid',
			'Far Masjid'
		]);
		expect(container.textContent).toContain('556 m away');
		expect(container.textContent).toContain('22.2 km away');
	});
});

describe('JumasList', () => {
	it('lists every jumua without countdowns on other days', () => {
		show([masjid(), masjid({ latitude: undefined, last_updated: '2026-01-01T00:00:00' })]);
		const { container } = render(JumasList);
		expect(container.querySelectorAll('li')).toHaveLength(4);
		expect(container.textContent).not.toContain('(in ');
		expect(container.querySelectorAll('ul')[1].className).toContain('opacity-40');
		expect(container.querySelectorAll('a[href^="https://maps.apple.com"]')).toHaveLength(1);
	});

	it('counts down to each jumua on Friday', () => {
		vi.setSystemTime(new Date('2026-12-11T18:30:00Z'));
		show([masjid()]);
		const { container } = render(JumasList);
		const [first, second] = container.querySelectorAll('li');
		expect(first.textContent).toContain('30m 0s ago');
		expect(first.querySelector('span')?.className).toContain('line-through');
		expect(second.textContent).toContain('in 30m 0s');
	});

	it('shows distances and sorts by distance when location is set', async () => {
		show([
			masjid({ display_name: 'Far Juma', latitude: 43.7, longitude: -79.7 }),
			masjid({ display_name: 'Near Juma', latitude: 43.505, longitude: -79.7 })
		]);
		const { container } = render(JumasList);
		userLocation.set({ latitude: 43.5, longitude: -79.7 });
		sortBy.set(ESortBy.Distance);
		await tick();

		expect([...container.querySelectorAll('h2')].map((h) => h.textContent?.trim())).toEqual([
			'Near Juma',
			'Far Juma'
		]);
		expect(container.textContent).toContain('556 m away');
	});
});

describe('SortToggle', () => {
	it('switches between Sort by distance, Locating…, and default label', async () => {
		const { container } = render(SortToggle);
		const button = () => container.querySelector('button') as HTMLButtonElement;
		expect(button().textContent?.trim()).toBe('Sort by distance');

		locating.set(true);
		await tick();
		expect(button().textContent?.trim()).toBe('Locating…');
		expect(button().disabled).toBe(true);

		locating.set(false);
		userLocation.set({ latitude: 43.5, longitude: -79.7 });
		await fireEvent.click(button());
		expect(get(sortBy)).toBe(ESortBy.Distance);
		expect(button().textContent?.trim()).toBe('Sort by time');

		await fireEvent.click(button());
		expect(get(sortBy)).toBe(ESortBy.Time);
		expect(button().textContent?.trim()).toBe('Sort by distance');
	});
});

describe('MasjidLastUpdated', () => {
	it('shows the time relative to now and keeps it current', async () => {
		const { container, component } = render(MasjidLastUpdated, { lastUpdated: '2026-12-08T11:00:00' });
		expect(container.textContent).toContain('Last updated');
		expect(container.querySelector('time')?.textContent).toBe('an hour ago');
		component.$set({ lastUpdated: '2026-12-06T11:00:00', isShort: true });
		await tick();
		expect(container.querySelector('time')?.textContent).toBe('2 days ago');
		expect(container.textContent).not.toContain('Last updated');
	});
});

describe('PrayerTimeChanged', () => {
	const textFor = (changedOn?: string) => render(PrayerTimeChanged, { changedOn }).container;

	it('highlights today and yesterday, and hides old changes', () => {
		expect(textFor('2026-12-08').querySelector('.text-danger')?.textContent?.trim()).toBe('Today');
		cleanup();
		expect(textFor('2026-12-07').querySelector('.text-warning')?.textContent?.trim()).toBe('Yesterday');
		cleanup();
		expect(textFor('2026-11-01').querySelector('span')).toBeNull();
		cleanup();
		expect(textFor(undefined).querySelector('span')).toBeNull();
	});
});

describe('SummaryCard', () => {
	it('shows today, the next prayer and the time left', () => {
		const { container } = render(SummaryCard, {
			nextPrayer: { name: 'asr' },
			timeRemainingForNextPrayer: { hours: 1, minutes: 2, seconds: 3 }
		});
		expect(container.textContent).toContain('Tuesday');
		expect(container.textContent).toContain('08 Dec 2026');
		expect(container.textContent).toContain('asr');
		expect(container.textContent?.replace(/\s+/g, '')).toContain('01hours:02minutes:03seconds');
	});

	it('pads the counter', () => {
		const { container } = render(DurationCounter, { duration: { hours: 0, minutes: 5, seconds: 45 } });
		expect(container.textContent?.replace(/\s+/g, '')).toBe('00hours:05minutes:45seconds');
	});
});

describe('navigation', () => {
	it('marks the current tab', () => {
		const { container } = render(GroupByTabs, { groupBy: EGroupBy.jumas });
		expect(container.querySelector('.tab-active')?.getAttribute('href')).toBe('/jumas');
		expect(container.querySelectorAll('a')).toHaveLength(3);
	});

	it('filters the masjids while typing a search', async () => {
		show([masjid(), masjid({ display_name: 'Other', address: '2 Side Rd' })]);
		const { container } = render(Navbar);
		const input = container.querySelector('input') as HTMLInputElement;
		await fireEvent.input(input, { target: { value: 'side' } });
		expect(get(filteredMasjids).map(([id]) => id)).toEqual(['m1']);
		expect(get(masjids)).toHaveLength(2);
	});
});

describe('uikit', () => {
	it('renders the simple pieces', () => {
		expect(render(SubscribeButton).container.textContent).toContain('Get iqama change alerts');
		expect(render(Divider).container.querySelector('.divider')).not.toBeNull();
		expect(render(Spacer).container.firstElementChild).not.toBeNull();
		expect(render(SideOver, { id: 'side' }).container.querySelector('input#side')).not.toBeNull();
	});

	it('colours alerts and toasts by type', () => {
		expect(render(Alert, { type: EAlertType.Error }).container.querySelector('.alert-error svg')).not.toBeNull();
		expect(render(Alert).container.querySelector('.alert-info')).not.toBeNull();
		expect(render(Toast, { type: EAlertType.Success }).container.querySelector('.alert-success')).not.toBeNull();
	});
});
