<script lang="ts">
	import { SUBSCRIPTION_SIDEOVER_ID } from '$lib/constants';
	import { subscribeToMasjid } from '$lib/service';
	import { toast } from '$lib/stores/toast';
	import { TURNSTILE_SITE_KEY, renderTurnstile } from '$lib/turnstile';
	import { onMount } from 'svelte';

	export let sideInputElement: HTMLInputElement;

	let turnstileElement: HTMLDivElement;
	let turnstile: Awaited<ReturnType<typeof renderTurnstile>> | undefined;

	onMount(async () => {
		if (!TURNSTILE_SITE_KEY) return;
		try {
			turnstile = await renderTurnstile(turnstileElement);
		} catch {
			toast.error('Could not load the human verification, please reload the page');
		}
	});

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
			toast.error('Please complete the human verification');
			return;
		}

		subscribeToMasjid({ email, turnstileToken });

		sideInputElement.checked = false;
		form.reset();
		turnstile?.reset();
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
