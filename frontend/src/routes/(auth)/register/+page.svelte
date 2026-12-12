<script lang="ts">
	import { dirtyEnhance } from '$lib/dirty';
	import { getOAuthProviderName } from '$lib/oauth';
	import { m } from '$lib/paraglide/messages.js';
	import Section from '$lib/Section.svelte';
	import Turnstile from '$lib/Turnstile.svelte';
	import { callErrorToast } from '$lib/toast';

	let { form, data } = $props();

	let oauthProviders = $derived(data.oauthProviders ?? []);

	$effect(() => {
		if (form?.missing) {
			callErrorToast(m.tiny_round_shark_express());
		}
		if (form?.mismatch) {
			callErrorToast(m.front_clean_termite_treat());
		}
	});
</script>

<Section title={m.blue_whole_camel_type()}>
	<form method="POST" action="?/register" use:dirtyEnhance>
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
								maxlength="32"
								value={form?.username ?? ''}
							/></td
						>
					</tr>
					{#if data.inviteRequired}
						<tr>
							<th
								><label for="invite"
									>{m.tiny_great_robin_commend()} (<a href="/wiki/about">?</a>)</label
								></th
							>
							<td><input id="invite" required type="text" name="invite" class="w-full" /></td>
						</tr>
					{/if}
					<tr>
						<th><label for="email">{m.register_email_optional()}</label></th>
						<td>
							<input
								id="email"
								type="email"
								name="email"
								class="w-full"
								value={form?.email ?? ''}
							/>
							<p class="text-otodb-content-fainter mt-1 text-xs">
								{m.register_email_optional_hint()}
							</p>
						</td>
					</tr>
					<tr>
						<th><label for="password">{m.vexed_merry_niklas_greet()}</label></th>
						<td><input id="password" required type="password" name="password" class="w-full" /></td>
					</tr>
					<tr>
						<th><label for="confirm">{m.lofty_pretty_maggot_hope()}</label></th>
						<td><input id="confirm" required type="password" name="confirm" class="w-full" /></td>
					</tr>
				</tbody>
			</table>
		</div>
		<Turnstile action="register" />
		<div class="mt-2">
			<input type="submit" value={m.blue_whole_camel_type()} />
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
