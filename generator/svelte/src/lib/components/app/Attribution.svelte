<script lang="ts">
	import type { TAttribution } from '$lib/types';

	export let attribution: TAttribution | undefined;
</script>

{#if attribution}
	<p class="text-xs text-base-content/60">
		<a href={attribution.url} target="_blank" rel="noopener noreferrer">{attribution.text}</a>
		· <a href={attribution.report_url} target="_blank" rel="noopener noreferrer">Report an error</a>
		{#if attribution.claim_url}
			· <a href={attribution.claim_url} target="_blank" rel="noopener noreferrer">Claim this masjid</a>
		{/if}
	</p>
{/if}
