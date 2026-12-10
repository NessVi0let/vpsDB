<script lang="ts">
	import { dirtyEnhance } from '$lib/dirty';
	import { getOAuthProviderName } from '$lib/oauth';
	import { m } from '$lib/paraglide/messages.js';
	import Section from '$lib/Section.svelte';
	import { callErrorToast } from '$lib/toast';
	import Turnstile from '$lib/Turnstile.svelte';

	let { data, form } = $props();

	let providerName = $derived(getOAuthProviderName(data.provider));

	$effect(() => {
		if (form?.missing) {
			callErrorToast(m.tiny_round_shark_express());
		}
	});
</script>

<Section title={m.oauth_complete_title()}>
	<p>{m.oauth_complete_intro({ provider: providerName })}</p>
	<p class="text-otodb-content-fainter mt-1 text-xs">{m.oauth_privacy_note()}</p>

	<form method="POST" use:dirtyEnhance class="mt-4">
		<table>
			<tbody>
				<tr>
					<th><label for="username">{m.careful_cozy_elk_dare()}</label></th>
					<td>
						<input
							id="username"
							required
							type="text"
							name="username"
							maxlength="32"
							value={form?.username ?? ''}
						/>
					</td>
				</tr>
				{#if data.inviteRequired}
					<tr>
						<th>
							<label for="invite"
								>{m.tiny_great_robin_commend()} (<a href="/wiki/about">?</a>)</label
							>
						</th>
						<td><input id="invite" required type="text" name="invite" /></td>
					</tr>
				{/if}
			</tbody>
		</table>
		<Turnstile action="register" />
		<div class="mt-2">
			<input type="submit" value={m.oauth_complete_submit()} />
		</div>
	</form>
</Section>
