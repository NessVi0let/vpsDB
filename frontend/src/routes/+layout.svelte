<script lang="ts">
	import { afterNavigate, beforeNavigate } from '$app/navigation';
	import { page } from '$app/state';
	import Banner from '$lib/Banner.svelte';
	import Footer from '$lib/Footer/Footer.svelte';
	import GlobalSideNav from '$lib/GlobalSideNav/GlobalSideNav.svelte';
	import Icon from '$lib/Icon/Icon.svelte';
	import LoadingIndicator from '$lib/LoadingIndicator/LoadingIndicator.svelte';
	import Section from '$lib/Section.svelte';
	import { languages, resolveLanguageKeyById } from '$lib/enums/language';
	import type { ErrorPayload } from '$lib/errors';
	import { m } from '$lib/paraglide/messages.js';
	import { defineCustomClientStrategy } from '$lib/paraglide/runtime';
	import { ThemePref } from '$lib/schema';
	import { themes } from '$lib/themes/themes';
	import { callApiErrorToast, callErrorToast } from '$lib/toast';
	import { getLocalPref, getStoredPrefs, updateLocalPrefs } from '$lib/ui';
	import { Toaster } from 'svelte-sonner';
	import '../app.css';

	let { data, children } = $props();

	defineCustomClientStrategy('custom-userPreference', {
		getLocale: () => {
			const lang = data.user?.prefs.LANGUAGE ?? getStoredPrefs().LANGUAGE; // Don't want our default behaviour here
			return lang ? resolveLanguageKeyById(lang) : undefined;
		},
		setLocale: (locale) => {
			if (!data.user)
				updateLocalPrefs({ LANGUAGE: languages[locale as keyof typeof languages].id });
		}
	});

	$effect(() => {
		const f = page.form;
		if (
			f &&
			typeof f === 'object' &&
			'failed' in f &&
			f.failed === true &&
			'code' in f &&
			typeof f.code === 'number'
		) {
			callApiErrorToast({
				code: f.code,
				data: 'errorData' in f ? (f.errorData as ErrorPayload) : null
			});
		}
	});

	function isTurnstileError(reason: unknown): boolean {
		if (!reason || typeof reason !== 'object') return false;
		const r = reason as { name?: string; message?: string };
		return r.name === 'TurnstileError' || (r.message?.includes('Turnstile') ?? false);
	}

	function handleError(e: Event) {
		const err = e as ErrorEvent;
		const reason = err.error ?? err.message;
		console.error(reason);
		if (isTurnstileError(reason) || err.filename?.includes('challenges.cloudflare.com')) return;
		callErrorToast(m.ideal_soft_falcon_urge());
	}

	function handleRejection(e: PromiseRejectionEvent) {
		console.error(e.reason);
		if (isTurnstileError(e.reason)) return;
		callErrorToast(m.ideal_soft_falcon_urge());
	}

	let boundaryError: unknown = $state(null);
	let boundaryReset: () => void = $state(() => {});
	let isMobileNavOpen = $state(false);

	function handleBoundaryError(e: unknown, reset: () => void) {
		console.error(e);
		boundaryError = e;
		boundaryReset = reset;
	}

	beforeNavigate(({ cancel, type }) => {
		if (
			type !== 'form' &&
			type !== 'goto' &&
			Array.from(document.querySelectorAll('form')).some((form) => form.dataset.dirty)
		)
			if (!confirm(m.raw_actual_mallard_exhale())) cancel();
	});
	afterNavigate(() => {
		if (boundaryError) {
			boundaryError = null;
			boundaryReset();
		}
	});

	// Canonical URLs strip the query string except for params a route declares
	// as content-significant (e.g. pagination) via head.canonicalParams
	const canonicalUrl = $derived.by(() => {
		const query = ((page.data.head?.canonicalParams ?? []) as string[])
			.map((key) => [key, page.url.searchParams.get(key)])
			.filter(([, value]) => value)
			.map(([key, value]) => `${key}=${encodeURIComponent(value!)}`)
			.join('&');
		return page.url.origin + page.url.pathname + (query ? `?${query}` : '');
	});

	// theme switcher
	$effect(() => {
		document.documentElement.setAttribute(
			'data-theme',
			themes[data.user?.prefs?.THEME ?? getLocalPref('THEME') ?? ThemePref.Default].key
		);
	});
</script>

<svelte:window onerror={handleError} onunhandledrejection={handleRejection} />

<svelte:head>
	{#if page.data.head?.title}
		<title>{page.data.head.title} | vpsDB</title>
		<meta property="og:title" content={page.data.head.title} />
		<meta name="twitter:title" content={page.data.head.title} />
	{:else}
		<title>vpsDB</title>
		<meta property="og:title" content="vpsDB" />
		<meta name="twitter:title" content="vpsDB" />
	{/if}
	{#if page.data.head?.description}
		<meta name="description" content={page.data.head.description} />
		<meta property="og:description" content={page.data.head.description} />
		<meta name="twitter:description" content={page.data.head.description} />
	{/if}
	{#if page.data.head?.image}
		<meta property="og:image" content={page.data.head.image} />
		<meta name="twitter:image" content={page.data.head.image} />
		<meta name="twitter:card" content="summary_large_image" />
	{:else}
		<meta name="twitter:card" content="summary" />
	{/if}
	<meta property="og:type" content={page.data.head?.ogType ?? 'website'} />
	<link rel="canonical" href={canonicalUrl} />
	<meta property="og:url" content={canonicalUrl} />
	{#if page.data.head?.noindex}
		<meta name="robots" content="noindex" />
	{/if}
	{#if page.data.head?.isExplicit}
		<meta name="rating" content="adult" />
	{/if}
</svelte:head>

<a href="#content" class="absolute z-50 transform-[translateY(-100%)] focus:transform-none">
	{m.round_extra_impala_fry()}
</a>

<div class="text-otodb-content-primary">
	<div id="bg-marker" class="bg-otodb-bg-primary fixed h-lvh w-full"></div>
	<LoadingIndicator />
	<Toaster
		expand={true}
		position="bottom-right"
		toastOptions={{
			unstyled: true,
			classes: {
				toast:
					'bg-otodb-bg-faint text-otodb-content-color flex p-2 gap-3 border-otodb-fainter-content border'
			}
		}}
	/>
	<header
		class="border-otodb-content-faint bg-otodb-bg-primary/95 sticky top-0 z-30 flex items-center justify-between gap-2 border-b px-3 py-2 md:hidden"
	>
		<div class="flex min-w-0 items-center gap-2">
			<button
				type="button"
				class="flex h-9 w-9 shrink-0 items-center justify-center"
				aria-label={m.clean_kind_stork_affirm()}
				aria-expanded={isMobileNavOpen}
				aria-controls="global-side-nav"
				onclick={() => (isMobileNavOpen = !isMobileNavOpen)}
			>
				<span class="icon-[gravity-ui--bars] size-5" aria-hidden="true"></span>
			</button>
			<address class="min-w-0 truncate font-mono text-lg italic">
				<a href="/" class="no-underline!">
					{m.mild_loud_shad_enchant({ type: 'vpsDB', name: m.glad_born_mouse_taste() })}
				</a>
			</address>
		</div>
		{#if data.user}
			<a
				href="/notifications"
				title={m.free_keen_wren_exhale()}
				aria-label={m.free_keen_wren_exhale()}
				class="border-otodb-content-faint bg-otodb-bg-faint flex h-9 min-w-9 shrink-0 items-center justify-center gap-1 border px-2 no-underline!"
			>
				{#if data.user.notifs_nonsub_count > 0}
					<span class="text-xs font-bold tabular-nums">{data.user.notifs_nonsub_count}</span>
				{/if}
				<Icon
					key={data.user.notifs_count > 0 ? 'notifications-unread' : 'notifications'}
					class="size-4"
					decorative
				/>
			</a>
		{/if}
	</header>

	<header class="relative col-span-2 hidden px-6 py-16 md:block md:px-48">
		<address class="font-mono text-2xl italic">
			<a href="/" class="no-underline!">
				{m.mild_loud_shad_enchant({ type: 'vpsDB', name: m.glad_born_mouse_taste() })}
			</a>
		</address>
	</header>

	<div class="relative mx-auto mt-3 w-full gap-x-4 px-2 sm:px-4 md:mt-0 md:flex md:items-start">
		<GlobalSideNav bind:isOpen={isMobileNavOpen} user={data.user} stats={data.stats} />
		<div class="min-w-0 grow">
			<main id="content">
				<svelte:boundary onerror={handleBoundaryError}>
					{@render children()}
					{#snippet failed()}
						<Section title={m.careful_gross_husky_grasp()}>
							<Banner variant="danger" title={m.key_pink_pigeon_treasure()}>
								<p>{m.ideal_soft_falcon_urge()}</p>
							</Banner>
						</Section>
					{/snippet}
				</svelte:boundary>
			</main>
			<Footer user={data.user}></Footer>
		</div>
	</div>
</div>
