<script lang="ts">
	import { enhance } from '$app/forms';
	import { invalidateAll } from '$app/navigation';
	import Banner from '$lib/Banner.svelte';
	import Section from '$lib/Section.svelte';
	import client from '$lib/api';
	import { enumValues, VideoPlatformPrefNames } from '$lib/enums.js';
	import { languages } from '$lib/enums/language.js';
	import { set_lang } from '$lib/languages.js';
	import { getOAuthErrorMessage, getOAuthProviderName } from '$lib/oauth';
	import { m } from '$lib/paraglide/messages.js';
	import { getLocale, locales } from '$lib/paraglide/runtime';
	import { OAuthProvider, ThemePref, VideoPlatformPref } from '$lib/schema.js';
	import { themeDisplayOrder, themes } from '$lib/themes/themes.js';
	import { callSuccessToast } from '$lib/toast';
	import { getLocalPrefs, updateLocalPrefs } from '$lib/ui.js';

	let { data, form } = $props();

	let oauthConnections = $derived(data.oauthConnections);
	let visibleOAuthProviders = $derived.by(() => {
		if (!oauthConnections) return [] as OAuthProvider[];
		const set = new Set<OAuthProvider>([
			...oauthConnections.enabled_providers,
			...oauthConnections.connected_providers
		]);
		return [OAuthProvider.google, OAuthProvider.discord].filter((p) => set.has(p));
	});
	let oauthErrorMessage = $derived(getOAuthErrorMessage(data.oauthError));

	$effect(() => {
		if (typeof form?.disconnectedProvider === 'string') {
			callSuccessToast(
				m.oauth_disconnected_toast({
					provider: getOAuthProviderName(form.disconnectedProvider)
				})
			);
		}
	});

	let local_prefs = $state(getLocalPrefs());
	let pendingTheme = $state<ThemePref | null>(null);
	let pendingVideoPlatform = $state<VideoPlatformPref | null>(null);
	let pendingPreferAuthor = $state<boolean | null>(null);

	let current_theme = $derived(pendingTheme ?? data.user?.prefs?.THEME ?? local_prefs.THEME);
	let video_platform = $derived(
		pendingVideoPlatform ?? data.user?.prefs?.VIDEO_PLATFORM ?? local_prefs.VIDEO_PLATFORM
	);
	let prefer_author_upload = $derived(
		pendingPreferAuthor ??
			data.user?.prefs?.PREFER_AUTHOR_UPLOAD ??
			local_prefs.PREFER_AUTHOR_UPLOAD
	);
	// "Prefer author uploads" only applies once a specific platform is chosen
	let platform_selected = $derived(video_platform !== VideoPlatformPref.Auto);
	let prefer_author = $derived(platform_selected && prefer_author_upload);

	let themeSaveSeq = 0;
	let themeSaveQueue: Promise<void> = Promise.resolve();
	let prefsSaveSeq = 0;
	let prefsSaveQueue: Promise<void> = Promise.resolve();

	function changeTheme(theme: ThemePref) {
		pendingTheme = theme;
		document.documentElement.setAttribute('data-theme', themes[theme].key);

		if (data.user) {
			const seq = ++themeSaveSeq;
			themeSaveQueue = themeSaveQueue
				.catch(() => {})
				.then(async () => {
					const { error } = await client.POST('/api/user/prefs', { fetch, body: { THEME: theme } });
					if (seq === themeSaveSeq) {
						await invalidateAll();
						pendingTheme = null;
						if (error) {
							const fallback = data.user?.prefs?.THEME ?? local_prefs.THEME;
							document.documentElement.setAttribute('data-theme', themes[fallback].key);
						}
					}
				});
		} else {
			updateLocalPrefs({ THEME: theme });
			local_prefs = getLocalPrefs();
			pendingTheme = null;
		}
	}

	function savePrefs(nextPlatform: VideoPlatformPref, nextPreferAuthor: boolean) {
		const effectivePreferAuthor = nextPlatform !== VideoPlatformPref.Auto && nextPreferAuthor;
		const body = {
			VIDEO_PLATFORM: nextPlatform,
			PREFER_AUTHOR_UPLOAD: effectivePreferAuthor
		};
		pendingVideoPlatform = nextPlatform;
		pendingPreferAuthor = effectivePreferAuthor;

		if (data.user) {
			const seq = ++prefsSaveSeq;
			prefsSaveQueue = prefsSaveQueue
				.catch(() => {})
				.then(async () => {
					try {
						await client.POST('/api/user/prefs', { fetch, body });
					} finally {
						if (seq === prefsSaveSeq) {
							await invalidateAll();
							pendingVideoPlatform = null;
							pendingPreferAuthor = null;
						}
					}
				});
		} else {
			updateLocalPrefs(body);
			local_prefs = getLocalPrefs();
			pendingVideoPlatform = null;
			pendingPreferAuthor = null;
		}
	}
</script>

<Section title={m.orange_born_seal_ascend()}>
	<div class="flex flex-col gap-8">
		{#if false}<div>
				<label for="language" class="font-bold">{m.hour_loud_squirrel_ascend()}</label>
				<div class="mt-1 flex items-center gap-2">
					<select
						id="language"
						value={getLocale()}
						onchange={(e) => {
							set_lang(e.currentTarget.value as (typeof locales)[number], !!data.user);
						}}
					>
						{#each locales as l (l)}
							<option value={l}>{languages[l].name}</option>
						{/each}
					</select>
					<span class="text-otodb-content-fainter italic">{m.calm_wide_swan_rest()}</span>
				</div>
			</div>{/if}

		<div>
			<div id="theme-label" class="font-bold">{m.acidic_sound_opossum_bump()}</div>
			<div
				class="3xl:grid-cols-5 mt-2 grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
				role="radiogroup"
				aria-labelledby="theme-label"
			>
				{#each themeDisplayOrder as theme (theme)}
					<div
						class="bg-otodb-bg-faint hover:bg-otodb-bg-fainter aria-checked:bg-otodb-bg-fainter cursor-pointer border pb-4 text-center text-lg"
						role="radio"
						aria-checked={current_theme === theme}
						tabindex="0"
						onclick={() => changeTheme(theme)}
						onkeydown={(e) => {
							if (e.key === 'Enter' || e.key === ' ') changeTheme(theme);
						}}
					>
						<img
							src={themes[theme].preview}
							alt={themes[theme].nameFn()}
							class="mb-4 h-48 w-full object-cover"
							width={240}
							height={180}
						/>
						{themes[theme].nameFn()}
					</div>
				{/each}
			</div>
		</div>

		<div>
			<label for="video_platform" class="font-bold">{m.merry_bold_finch_soar()}</label>
			<div class="mt-1 flex flex-wrap items-center gap-2">
				<select
					id="video_platform"
					value={String(video_platform)}
					onchange={(e) => {
						const nextPlatform = Number(e.currentTarget.value) as VideoPlatformPref;
						savePrefs(nextPlatform, prefer_author_upload);
					}}
				>
					{#each enumValues(VideoPlatformPref) as platform (platform)}
						<option value={String(platform)}>{VideoPlatformPrefNames[platform]()}</option>
					{/each}
				</select>
				<span class="text-otodb-content-fainter italic">{m.noble_brave_quail_soar()}</span>
			</div>
		</div>

		<div class={[!platform_selected && 'opacity-50']}>
			<label for="prefer_author" class="font-bold">{m.lush_keen_robin_perch()}</label>
			<div class="mt-1 flex items-center gap-2">
				<input
					id="prefer_author"
					type="checkbox"
					disabled={!platform_selected}
					checked={prefer_author}
					onchange={(e) => {
						savePrefs(video_platform, e.currentTarget.checked);
					}}
				/>
				<span class="text-otodb-content-fainter italic">{m.tidy_warm_seal_glide()}</span>
			</div>
		</div>

		{#if data.user && oauthConnections && visibleOAuthProviders.length > 0}
			<div class="border-otodb-content-faint border-t pt-6">
				<h2 class="mb-2 font-bold">{m.settings_oauth_title()}</h2>

				{#if oauthErrorMessage}
					<Banner variant="danger">
						<p>{oauthErrorMessage}</p>
					</Banner>
				{/if}

				{#if data.oauthConnected}
					<Banner variant="info">
						<p>
							{m.oauth_connected_toast({
								provider: getOAuthProviderName(data.oauthConnected)
							})}
						</p>
					</Banner>
				{/if}

				{#if oauthConnections.is_restricted}
					<Banner variant="warning">
						<p>{m.settings_oauth_restricted_note()}</p>
					</Banner>
				{/if}

				<div class="mt-2 overflow-x-auto">
					<table>
						<tbody>
							{#each visibleOAuthProviders as provider (provider)}
								{@const isConnected = oauthConnections.connected_providers.includes(provider)}
								{@const isEnabled = oauthConnections.enabled_providers.includes(provider)}
								<tr>
									<th class="whitespace-nowrap">{getOAuthProviderName(provider)}</th>
									<td class="whitespace-nowrap">
										{isConnected
											? m.settings_oauth_status_connected()
											: m.settings_oauth_status_not_connected()}
									</td>
									<td>
										{#if isConnected}
											<form
												method="POST"
												action="?/oauth_disconnect"
												use:enhance={({ cancel }) => {
													if (
														!confirm(
															m.settings_oauth_disconnect_confirm({
																provider: getOAuthProviderName(provider)
															})
														)
													) {
														cancel();
													}
												}}
											>
												<input type="hidden" name="provider" value={provider} />
												<button
													type="submit"
													class="px-3 py-1"
													disabled={!oauthConnections.can_disconnect}
												>
													{m.settings_oauth_disconnect()}
												</button>
											</form>
										{:else if isEnabled}
											<form method="POST" action="?/oauth_connect">
												<input type="hidden" name="provider" value={provider} />
												<button
													type="submit"
													class="px-3 py-1"
													disabled={oauthConnections.is_restricted}
												>
													{m.settings_oauth_connect()}
												</button>
											</form>
										{/if}
									</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</div>

				<div class="mt-3 space-y-1">
					<p class="text-otodb-content-fainter text-xs">
						{oauthConnections.has_password
							? m.settings_oauth_password_note_set()
							: m.settings_oauth_password_note_unset()}
						<a href="/reset_password" class="ml-1">{m.settings_oauth_set_password_link()}</a>
					</p>
					<p class="text-otodb-content-fainter text-xs">{m.oauth_privacy_note()}</p>
				</div>
			</div>
		{/if}
	</div>
</Section>
