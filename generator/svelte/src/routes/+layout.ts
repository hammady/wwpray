import { browser } from '$app/environment';
import type { TMasjidsJSON } from '$lib/types';
import entries from 'lodash/entries';
import type { LayoutLoad } from './$types';
import { getFilteredMasjids } from '$lib/utils';

export const prerender = true;

export const load: LayoutLoad = async () => {
	const data = (await import('./notified.json')) as TMasjidsJSON;
	const searchParams = browser ? new URLSearchParams(location.search) : null;

	const search = (browser && searchParams?.get('search')) || '';

	// A to Z by the name shown ("Al-Abbas" before "Al Falah"); the data file is ordered
	// by the scraper's internal names
	const masjids = entries(data.masjids).sort(([, a], [, b]) =>
		a.display_name.localeCompare(b.display_name, 'en', { ignorePunctuation: true })
	);
	const filteredMasjids = getFilteredMasjids(search, masjids);

	const message = searchParams?.get('message');

	return {
		masjids,
		filteredMasjids,
		message
	};
};
