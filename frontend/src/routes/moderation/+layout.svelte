<script lang="ts">
	import Section from '$lib/Section.svelte';
	import { m } from '$lib/paraglide/messages.js';

	let { data, children } = $props();
</script>

<Section title={m.minor_inner_lynx_adapt()} menuLinks={data.links}>
	{@render children()}
</Section>
