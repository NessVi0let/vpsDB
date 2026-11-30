<script lang="ts">
	import Section from '$lib/Section.svelte';

	import { m } from '$lib/paraglide/messages.js';
	import { dirtyEnhance } from '$lib/dirty';
	import { callErrorToast } from '$lib/toast';

	let { form } = $props();

	$effect(() => {
		if (form?.failed) {
			callErrorToast(m.green_due_javelina_pop());
		}
	});
</script>

<Section
	title={m.proof_heroic_rat_cuddle()}
	menuLinks={[
		{ pathname: 'list/new', title: m.swift_dry_gecko_boost() },
		{ pathname: 'list/import', title: m.kind_tiny_lemur_praise() }
	]}
>
	<p>{m.mild_loud_shad_enchant({ type: m.nimble_drab_gorilla_cut(), name: '' })}</p>
	<ul>
		<li>{m.import_youtube_playlists()}</li>
		<li>{m.import_niconico_mylists()}</li>
		<li>{m.import_bilibili_playlists()}</li>
		<li>{m.import_soundcloud_playlists()}</li>
	</ul>
	<form use:dirtyEnhance method="POST">
		<table>
			<tbody>
				<tr
					><th><label for="url">URL</label></th><td
						><input type="text" name="url" value={form?.url ?? ''} /></td
					></tr
				>
			</tbody>
		</table>
		<input type="submit" />
	</form>
</Section>
