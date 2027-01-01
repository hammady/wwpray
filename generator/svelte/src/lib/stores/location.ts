import { ESortBy } from '$lib/constants';
import type { TCoordinates } from '$lib/types';
import { get, writable } from 'svelte/store';
import { toast } from './toast';

export const userLocation = writable<TCoordinates | null>(null);
export const sortBy = writable<ESortBy>(ESortBy.Time);
export const locating = writable<boolean>(false);

/** Requests the user's current position if not already known, then sorts by distance. */
export const requestSortByDistance = (): Promise<boolean> => {
	if (get(userLocation)) {
		sortBy.set(ESortBy.Distance);
		return Promise.resolve(true);
	}

	if (typeof navigator === 'undefined' || !navigator.geolocation) {
		toast.error('Geolocation is not supported by your browser');
		return Promise.resolve(false);
	}

	locating.set(true);
	return new Promise((resolve) => {
		navigator.geolocation.getCurrentPosition(
			(pos) => {
				locating.set(false);
				userLocation.set({
					latitude: pos.coords.latitude,
					longitude: pos.coords.longitude
				});
				sortBy.set(ESortBy.Distance);
				resolve(true);
			},
			() => {
				locating.set(false);
				toast.error('Unable to get your location. Please allow location access to sort by distance.');
				resolve(false);
			},
			{ timeout: 10000, maximumAge: 60_000 }
		);
	});
};
