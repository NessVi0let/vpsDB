<script lang="ts">
	import Banner from '$lib/Banner.svelte';
	import { dirtyEnhance } from '$lib/dirty';
	import { getOAuthErrorMessage, getOAuthProviderName } from '$lib/oauth';
	import { m } from '$lib/paraglide/messages.js';
	import Section from '$lib/Section.svelte';
	import { callErrorToast } from '$lib/toast';
	import Turnstile from '$lib/Turnstile.svelte';

	let { data, form } = $props();

	let oauthErrorMessage = $derived(getOAuthErrorMessage(data?.oauthError));
	let oauthProviders = $derived(data?.oauthProviders ?? []);

	$effect(() => {
		if (form?.missing) {
			callErrorToast(m.tiny_round_shark_express());
		}
	});
</script>

<Section title={m.inner_stale_anteater_walk()}>
	{#if oauthErrorMessage}
		<Banner variant="danger">
			<p>{oauthErrorMessage}</p>
		</Banner>
	{/if}
	<form method="POST" action="?/login" use:dirtyEnhance>
		<div class="overflow-x-auto">
			<table class="w-full sm:w-auto">
				<tbody>
					<tr>
						<th><label for="username">{m.careful_cozy_elk_dare()}</label></th>
						<td
							><input
								id="username"
								required
								type="text"
								name="username"
								class="w-full"
								value={form?.username ?? ''}
							/></td
						>
					</tr>
					<tr>
						<th><label for="password">{m.vexed_merry_niklas_greet()}</label></th>
						<td><input id="password" required type="password" name="password" class="w-full" /></td>
					</tr>
				</tbody>
			</table>
		</div>
		<address class="mt-2">
			<a href="/reset_password">{m.zippy_tense_raven_favor()}</a>
		</address>
		<Turnstile action="login" />
		<div class="mt-2">
			<input type="submit" value={m.inner_stale_anteater_walk()} />
		</div>
	</form>

	{#if oauthProviders.length > 0}
		<hr class="my-5" />
		<div>
			<h2 class="mb-2 font-bold">{m.oauth_section_or()}</h2>
			<div class="flex flex-wrap items-center gap-2">
				{#each oauthProviders as provider (provider)}
					<form method="POST" action="?/oauth">
						<input type="hidden" name="provider" value={provider} />
						{#if data?.from}
							<input type="hidden" name="next" value={data.from} />
						{/if}
						<button type="submit" class="px-3 py-1">
							{m.oauth_continue_with({ provider: getOAuthProviderName(provider) })}
						</button>
					</form>
				{/each}
			</div>
			<p class="text-otodb-content-fainter mt-2 text-xs">{m.oauth_privacy_note()}</p>
		</div>
	{/if}
</Section>
