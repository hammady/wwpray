<script lang="ts">
	import { ALERT_ICONS, type EAlertType } from '$lib/constants';
	import { fly } from 'svelte/transition';
	import Icon from '@krowten/svelte-heroicons/Icon.svelte';
	export let type: EAlertType;
	let classes = '';
	export { classes as class };
</script>

<div transition:fly={{ y: -16, duration: 300 }} class="alert {type} {classes}">
	<div class="flex items-center gap-2 min-w-0 text-white font-bold">
		<Icon name={ALERT_ICONS[type]} class="min-w-[1.5rem] min-h-[1.5rem] w-6 h-6 text-crrent" />
		<span class="min-w-0 break-words">
			<slot />
		</span>
	</div>
</div>
