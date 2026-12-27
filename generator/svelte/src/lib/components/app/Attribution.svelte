<script lang="ts">
	import type { TAttribution } from '$lib/types';
	import { getAttributionLinks } from '$lib/utils';

	export let attribution: TAttribution | undefined;

	$: links = getAttributionLinks(attribution);
</script>

{#if links.length}
	<p class="text-xs font-normal normal-case text-base-content/60">
		{#each links as { label, url }, i}
			{#if i > 0}{' · '}{/if}
			<a
				href={url}
				target="_blank"
				rel="noopener noreferrer"
				>{label}</a
			>
		{/each}
	</p>
{/if}
