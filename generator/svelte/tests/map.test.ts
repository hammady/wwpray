// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, fireEvent } from '@testing-library/svelte';
import { masjid } from './setup';

// records what the component asks Leaflet to draw
const leaflet = vi.hoisted(() => {
	type Marker = {
		options: { icon: { html: string } };
		popup: () => string;
		handlers: Record<string, (e: unknown) => void>;
	};
	const state = {
		markers: [] as Marker[],
		handlers: {} as Record<string, (e: unknown) => void>,
		map: {
			on: vi.fn((name: string, handler: (e: unknown) => void) => (state.handlers[name] = handler)),
			setView: vi.fn(),
			fitBounds: vi.fn(),
			closePopup: vi.fn(),
			remove: vi.fn()
		}
	};
	const addable = <T extends object>(layer: T) => Object.assign(layer, { addTo: vi.fn(() => layer) });
	const api = {
		map: vi.fn(() => state.map),
		tileLayer: () => addable({}),
		layerGroup: () => addable({ clearLayers: () => (state.markers = []) }),
		divIcon: (options: unknown) => options,
		latLng: (lat: number, lng: number) => [lat, lng],
		latLngBounds: (points: unknown) => points,
		circleMarker: () => {
			const marker = addable({ bindPopup: vi.fn() });
			return marker;
		},
		marker: (_at: unknown, options: Marker['options']) => {
			const marker = {
				options,
				popup: () => '',
				handlers: {} as Marker['handlers'],
				addTo() {
					state.markers.push(marker);
					return marker;
				},
				bindPopup(popup: () => string) {
					marker.popup = popup;
					return marker;
				},
				on(name: string, handler: (e: unknown) => void) {
					marker.handlers[name] = handler;
				}
			};
			return marker;
		}
	};
	return { state, api };
});
vi.mock('leaflet', () => ({ default: leaflet.api }));

import MasjidMap from '../src/lib/components/app/MasjidMap.svelte';
import { userLocation } from '../src/lib/stores/location';
import { get } from 'svelte/store';

const TUESDAY = '2026-12-08T12:00:00Z';
const FRIDAY = '2026-12-11T18:30:00Z';

type Position = (pos: { coords: { latitude: number; longitude: number } }) => void;
const geolocation = (locate?: (found: Position, failed: () => void) => void) =>
	Object.defineProperty(navigator, 'geolocation', {
		configurable: true,
		value: locate && { getCurrentPosition: locate }
	});

beforeEach(() => {
	vi.useFakeTimers();
	vi.setSystemTime(new Date(TUESDAY));
	leaflet.state.markers = [];
	leaflet.state.handlers = {};
	Object.values(leaflet.state.map).forEach((fn) => fn.mockClear());
	leaflet.api.map.mockClear();
	geolocation(undefined);
	userLocation.set(null);
});

afterEach(() => {
	cleanup();
	vi.useRealTimers();
	vi.restoreAllMocks();
});

async function show(entries: ReturnType<typeof masjid>[], showJumas = false) {
	const masjids = entries.map((m, i): [string, typeof m] => [`m${i}`, m]);
	const view = render(MasjidMap, { masjids, showJumas });
	await vi.advanceTimersByTimeAsync(10);
	return view;
}

const html = () => leaflet.state.markers.map((m) => m.options.icon.html);
const open = (index: number) => {
	const popup = { setContent: vi.fn() };
	leaflet.state.markers[index].handlers.popupopen({ popup });
	return popup;
};
const close = (index: number) => leaflet.state.markers[index].handlers.popupclose({});

describe('MasjidMap', () => {
	const attributed = () =>
		masjid({
			attribution: { text: 'By <X> & "Y"', url: 'https://x', report_url: 'https://r' }
		});

	it('puts the next prayer on a marker per located masjid', async () => {
		const past = masjid({ display_name: 'Early', last_updated: '2026-01-01T00:00:00' });
		past.iqamas.zuhr = { time: '6:00 AM', seconds_since_midnight_utc: 39600 };
		await show([attributed(), past, masjid({ latitude: undefined })]);

		expect(html()).toHaveLength(2);
		expect(html()[0]).toContain('Zuhr 1:00 PM');
		expect(html()[0]).toContain('marker-future');
		expect(html()[1]).toContain('marker-past marker-stale');
		expect(leaflet.state.map.fitBounds).toHaveBeenCalled();

		const content = leaflet.state.markers[0].popup();
		expect(content).toContain('in 6h 0m');
		expect(content).toContain('destination=Test%20Masjid%2C%201%20Main%20St');
		expect(content).toContain('By &lt;X> &amp; &quot;Y&quot;');
		expect(leaflet.state.markers[1].popup()).toContain('popup-time-past');
	});

	it('keeps the open popup ticking until it closes', async () => {
		await show([masjid()]);
		const popup = open(0);
		await vi.advanceTimersByTimeAsync(1000);
		expect(popup.setContent).toHaveBeenLastCalledWith(expect.stringContaining('popup-remaining-future'));
		close(0);
		popup.setContent.mockClear();
		await vi.advanceTimersByTimeAsync(1000);
		expect(popup.setContent).not.toHaveBeenCalled();
	});

	it('closes a popup when it is clicked', async () => {
		await show([masjid()]);
		const element = document.createElement('div');
		leaflet.state.handlers.popupopen({ popup: { getElement: () => element } });
		leaflet.state.handlers.popupopen({ popup: { getElement: () => undefined } });
		await fireEvent.click(element);
		expect(leaflet.state.map.closePopup).toHaveBeenCalled();
	});

	it('shows jumas without countdowns on other days', async () => {
		await show([masjid(), masjid({ jumas: [], jumas_seconds_since_midnight_utc: [] })], true);
		expect(html()[0]).toContain('Tap to show Jumaa prayers');
		expect(leaflet.state.markers[0].popup()).toContain('Second Prayer');
		expect(leaflet.state.markers[0].popup()).not.toContain('popup-remaining');
		expect(leaflet.state.markers[1].popup()).toContain('No Jumu\'ah times available');
		const popup = open(0);
		await vi.advanceTimersByTimeAsync(1000);
		expect(popup.setContent).toHaveBeenCalledWith(expect.stringContaining('popup-jumas'));
		close(0);
	});

	it('counts down to the next jumua on Friday', async () => {
		vi.setSystemTime(new Date(FRIDAY));
		vi.resetModules();
		// whether it is Friday is read when the component is created
		const done = masjid({ jumas: ['1:00 PM'], jumas_seconds_since_midnight_utc: [64800] });
		await show([masjid(), done], true);
		expect(html()[0]).toContain('Second Prayer: 2:00 PM (2/2 Jumaa prayers)');
		expect(html()[1]).toContain('No upcoming Jumaa prayers');
		expect(html()[1]).toContain('marker-past');
		const content = leaflet.state.markers[0].popup();
		expect(content).toContain('popup-remaining-past');
		expect(content).toContain('popup-remaining-future');
	});

	it('centres on the visitor when allowed', async () => {
		geolocation((found) => found({ coords: { latitude: 1, longitude: 2 } }));
		const { container } = await show([masjid()]);
		expect(leaflet.state.map.setView).toHaveBeenCalledWith([1, 2], 13);
		expect(leaflet.state.map.fitBounds).not.toHaveBeenCalled();
		expect(container.querySelector('.location-message')).toBeNull();
		expect(get(userLocation)).toEqual({ latitude: 1, longitude: 2 });
	});

	it('shows all masjids when location is refused, with a dismissable note', async () => {
		geolocation((_found, failed) => failed());
		const { container } = await show([masjid()]);
		expect(leaflet.state.map.fitBounds).toHaveBeenCalled();
		const note = container.querySelector('.location-message') as HTMLElement;
		expect(note.textContent).toContain('Location not shared');
		await fireEvent.keyDown(note, { key: 'a' });
		await fireEvent.keyDown(note, { key: 'Enter' });
		expect(container.querySelector('.location-message')).toBeNull();
	});

	it('can be dismissed with a click while waiting for location', async () => {
		geolocation(() => {});
		const { container } = await show([masjid()]);
		await fireEvent.click(container.querySelector('.location-message') as HTMLElement);
		expect(container.querySelector('.location-message')).toBeNull();
	});

	it('draws no map without located masjids, and survives Leaflet failing', async () => {
		const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
		await show([masjid({ latitude: undefined })]);
		expect(warn).toHaveBeenCalled();
		expect(leaflet.api.map).not.toHaveBeenCalled();
		cleanup();

		const error = vi.spyOn(console, 'error').mockImplementation(() => {});
		leaflet.api.map.mockImplementationOnce(() => {
			throw new Error('no canvas');
		});
		await show([masjid()]);
		expect(error).toHaveBeenCalled();
	});

	it('removes the map with the page', async () => {
		const view = await show([masjid()]);
		view.unmount();
		expect(leaflet.state.map.remove).toHaveBeenCalled();
	});
});
