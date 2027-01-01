<script lang="ts">
	import { SUBSCRIPTION_SIDEOVER_ID } from '$lib/constants';
	import { subscribeToMasjid } from '$lib/service';
	import { toast } from '$lib/stores/toast';
	import { TURNSTILE_SITE_KEY, renderTurnstile } from '$lib/turnstile';
	import { onDestroy } from 'svelte';

	export let sideInputElement: HTMLInputElement;

	let turnstileElement: HTMLDivElement;
	let turnstile: Awaited<ReturnType<typeof renderTurnstile>> | undefined;

	// Cloudflare counts every token it issues that the server never verifies, so the
	// widget only runs while someone is signing up, not on every page view
	let request: object | undefined;

	const showTurnstile = async () => {
		if (!TURNSTILE_SITE_KEY || request) return;
		const current = (request = {});
		try {
			const widget = await renderTurnstile(turnstileElement);
			// the panel may have been closed while the script was loading
			if (request === current) turnstile = widget;
			else widget.remove();
		} catch {
			request = undefined;
			toast.error('Could not load the human verification, please try again');
		}
	};

	// a token can only be used once, so the next sign-up gets a new widget
	const removeTurnstile = () => {
		request = undefined;
		turnstile?.remove();
		turnstile = undefined;
	};

	const onPanelToggle = () => {
		if (!sideInputElement.checked) removeTurnstile();
	};
	// adding the same listener again has no effect
	$: sideInputElement?.addEventListener('change', onPanelToggle);
	onDestroy(() => sideInputElement?.removeEventListener('change', onPanelToggle));

	// Progressive Enhancement
	// Works in case JS is enabled, otherwise the form will be submitted normally
	const onMasjidSubscribeSubmit = (e: Event) => {
		e.preventDefault();

		const form = e.target as HTMLFormElement;
		const formData = new FormData(form);
		const email = formData.get('email') as string;

		if (!email) {
			toast.error('Please enter a valid email');
			return;
		}

		const turnstileToken = turnstile?.getToken();
		if (TURNSTILE_SITE_KEY && !turnstileToken) {
			showTurnstile();
			toast.error('Please complete the human verification');
			return;
		}

		subscribeToMasjid({ email, turnstileToken });

		sideInputElement.checked = false;
		form.reset();
		removeTurnstile();
	};
</script>

<form
	class="flex flex-col flex-grow min-h-0 px-2 py-4 prose prose-li:my-0 prose-ul:px-0"
	method="GET"
	action={SUBSCRIPTION_SIDEOVER_ID}
	on:submit={onMasjidSubscribeSubmit}
>
	<h2>Subscribe to Masjid Prayer Times</h2>

	<div class="form-control w-full">
		<label for="email" class="label">
			<span class="label-text text-base font-medium">What is your email?</span>
		</label>
		<input
			type="email"
			name="email"
			id="email"
			placeholder="Type your email here"
			class="input input-bordered w-full"
			on:focus={showTurnstile}
			on:input={showTurnstile}
		/>
	</div>
	<p class="text-sm">
		We will email you a link where you choose your masjids. You get no alerts until you do.
	</p>
	{#if TURNSTILE_SITE_KEY}
		<div class="min-h-[65px]" bind:this={turnstileElement}></div>
	{/if}
	<div class="mt-auto flex items-center gap-4">
		<button class="btn btn-primary flex-[0.8]" type="submit"> Subscribe </button>
		<label
			for={SUBSCRIPTION_SIDEOVER_ID}
			class="flex-[0.2] btn btn-outline btn-neutral drawer-button"
		>
			Close
		</label>
	</div>
</form>
