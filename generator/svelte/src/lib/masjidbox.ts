import { env } from '$env/dynamic/public';

/** Masjidbox's page for adding a missing masjid to its directory. */
export const MASJIDBOX_SUGGEST_URL = 'https://dashboard.masjidbox.com/hub/suggest';

/**
 * Masjidbox only credits a project for links it issues at the time of the click,
 * so ask for one with the publishable key. Without a key, or if the request
 * fails, the plain page is used.
 */
export const openMasjidboxSuggest = async (event: MouseEvent) => {
	const key = env.PUBLIC_MASJIDBOX_PUBLISHABLE_KEY;
	if (!key) return; // follow the link as it is

	event.preventDefault();
	// open the tab now: browsers block tabs opened after waiting for a response
	const tab = window.open('', '_blank');
	let url = MASJIDBOX_SUGGEST_URL;
	try {
		const response = await fetch('https://hub.masjidbox.com/v1/referrals/link?surface=suggest', {
			headers: { Authorization: `Bearer ${key}` }
		});
		if (response.ok) {
			url = (await response.json()).url ?? url;
		}
	} catch (error) {
		console.error('Could not get a Masjidbox link', error);
	}
	if (tab) {
		tab.opener = null;
		tab.location.href = url;
	} else {
		window.location.href = url;
	}
};
