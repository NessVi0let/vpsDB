<script lang="ts">
	import { page } from '$app/state';
	import { hasUserLevel } from '$lib/enums/userLevel';
	import Icon from '$lib/Icon/Icon.svelte';
	import { m } from '$lib/paraglide/messages.js';
	import { Levels } from '$lib/schema';

	let {
		user,
		stats,
		isOpen = $bindable(false)
	}: {
		user: {
			level: Levels;
			username: string;
			notifs_nonsub_count: number;
			notifs_count: number;
		} | null;
		stats: {
			works: number;
			tags: number;
			songs: number;
			lists: number;
		};
		isOpen?: boolean;
	} = $props();

	let search_type = $state<'work' | 'tag' | 'list'>('work');

	let navEl: HTMLElement | undefined = $state();
	const closeSidebar = () => {
		isOpen = false;
	};

	$effect(() => {
		if (!isOpen) return;
		const isMobile = window.matchMedia('(max-width: 767px)').matches;
		if (!isMobile) return;
		const prevOverflow = document.body.style.overflow;
		document.body.style.overflow = 'hidden';
		return () => {
			document.body.style.overflow = prevOverflow;
		};
	});

	$effect(() => {
		const el = navEl;
		// Re-sync after client-side route changes as well
		void page.url.pathname;
		if (!el) return;

		let rafId: number | null = null;
		const syncMaxHeight = () => {
			rafId = null;
			const rawTop = Math.round(el.getBoundingClientRect().top);
			const maxTop = Math.max(16, window.innerHeight - 160);
			const top = Math.max(16, Math.min(rawTop, maxTop));
			el.style.setProperty('--nav-top', `${top}px`);
		};
		const scheduleSync = () => {
			if (rafId !== null) return;
			rafId = requestAnimationFrame(syncMaxHeight);
		};

		syncMaxHeight();
		window.addEventListener('scroll', scheduleSync, { passive: true });
		window.addEventListener('resize', scheduleSync, { passive: true });

		return () => {
			if (rafId !== null) cancelAnimationFrame(rafId);
			window.removeEventListener('scroll', scheduleSync);
			window.removeEventListener('resize', scheduleSync);
		};
	});
</script>

{#snippet link(pathname: string, title: string)}
	<li>
		<a
			href={pathname}
			class="aria-[current=page]:text-otodb-content-fainter block py-0.5 text-base no-underline md:inline md:py-0 md:text-sm"
			aria-current={page.url.pathname === pathname ? 'page' : undefined}
			onclick={closeSidebar}>{title}</a
		>
	</li>
{/snippet}

<svelte:window
	onkeydown={(e) => {
		if (e.key === 'Escape' && isOpen) closeSidebar();
	}}
/>

{#if isOpen}
	<button
		type="button"
		class="bg-otodb-bg-primary/70 fixed inset-0 z-40 border-none md:hidden"
		aria-label={m.mobile_menu_close()}
		onclick={closeSidebar}
	></button>
{/if}
<nav
	id="global-side-nav"
	bind:this={navEl}
	class={[
		'bg-otodb-bg-faint border-otodb-content-faint fixed top-0 left-0 z-50 m-0 h-dvh w-72 max-w-[85vw] flex-col gap-y-2 overflow-y-auto overscroll-contain border-r p-5 md:visible md:sticky md:top-4 md:z-auto md:flex md:h-auto md:w-[16.5rem] md:min-w-[16.5rem] md:shrink-0 md:border-r-0 md:bg-transparent md:py-0 md:pr-2 md:pl-0 md:after:content-none',
		isOpen ? 'flex' : 'hidden'
	]}
>
	<div
		class="border-otodb-content-faint mb-1 flex items-center justify-between border-b pb-2 md:hidden"
	>
		<span class="font-bold">{m.clean_kind_stork_affirm()}</span>
		<button
			type="button"
			class="flex h-9 w-9 items-center justify-center"
			aria-label={m.mobile_menu_close()}
			onclick={closeSidebar}
		>
			<span class="icon-[gravity-ui--xmark] size-5" aria-hidden="true"></span>
		</button>
	</div>

	<form
		target="_self"
		method="get"
		action="/{search_type}"
		class="flex w-full"
		onsubmit={closeSidebar}
	>
		<select bind:value={search_type} class="bg-otodb-bg-faint/75 shrink-0 pl-1">
			<option value="work">{m.grand_merry_fly_succeed()}</option>
			<option value="tag">{m.empty_legal_chicken_taste()}</option>
			<option value="list">{m.stale_loose_squid_cut()}</option>
		</select>
		<input
			type="text"
			name="query"
			placeholder="{m.mean_top_antelope_love()}..."
			class="bg-otodb-bg-faint/75 border-otodb-content-faint min-w-0 flex-1 px-2 py-1"
		/>
		<button
			type="submit"
			aria-label={m.mean_top_antelope_love()}
			class="bg-otodb-bg-faint/75 hover:bg-otodb-bg-fainter/75 shrink-0 px-2"
		>
			<span class="icon-[gravity-ui--magnifier]" aria-hidden="true"></span>
		</button>
	</form>

	<div
		class="md:border-otodb-content-faint md:bg-otodb-bg-faint/75 mt-4 md:mt-0 md:border md:px-3 md:py-2"
	>
		<div class="border-otodb-content-faint mb-2 border-b text-xs">
			{m.clean_kind_stork_affirm()}
		</div>
		<ul class="mt-2 list-none space-y-2 md:mt-0 md:space-y-0.5">
			{@render link('/', m.fine_late_chicken_quiz())}
			{@render link('/wiki/about', m.noble_fine_iguana_pull())}
			{@render link('/work', m.grand_merry_fly_succeed())}
			{@render link('/upload/add', `> ${m.fluffy_crisp_horse_imagine()}`)}
			{@render link('/work/stats', `> ${m.work_stats_nav_title()}`)}
			{@render link('/tag', m.empty_legal_chicken_taste())}
			{@render link('/song', m.grand_nice_pony_belong())}
			{@render link('/song_attribute', `> ${m.dull_plain_angelfish_cuddle()}`)}
			{@render link('/wiki', `${m.curly_zesty_pelican_aim()}`)}
			{@render link('/list', m.stale_loose_squid_cut())}
			{@render link('/thread/overview', m.just_salty_anaconda_nourish())}
			{@render link('/comments', m.same_broad_haddock_pinch())}
			{@render link('/user', m.bright_nimble_eagle_glide())}
			{@render link('/work/random', m.fuzzy_chunky_niklas_peek())}
		</ul>
	</div>
	<div
		class="md:border-otodb-content-faint md:bg-otodb-bg-faint/75 mt-4 md:mt-0 md:border md:px-3 md:py-2"
	>
		<div class="border-otodb-content-faint mb-2 flex items-center justify-between border-b text-xs">
			<span>{m.maroon_least_pony_evoke()}</span>
			{#if user}
				<a
					href="/notifications"
					title={m.free_keen_wren_exhale()}
					class="relative inline-flex items-center px-1.5 py-1 no-underline md:-top-0.5 md:p-0"
					onclick={closeSidebar}
				>
					{#if user.notifs_nonsub_count > 0}({user.notifs_nonsub_count}){/if}
					<Icon
						key={user.notifs_count > 0 ? 'notifications-unread' : 'notifications'}
						class="text-otodb-content-fainter ml-1 size-4"
						decorative
					/>
				</a>
			{/if}
		</div>
		<ul class="mt-2 list-none space-y-2 md:mt-0 md:space-y-0.5">
			{#if !user}
				{@render link('/login', m.inner_stale_anteater_walk())}
				{@render link('/register', m.blue_whole_camel_type())}
				{@render link(`/settings`, m.orange_born_seal_ascend())}
			{:else}
				{@render link(`/user/${user.username}`, m.petty_basic_sheep_win())}
				{@render link(`/user/${user.username}/lists`, m.jumpy_honest_mole_exhale())}
				{@render link(`/user/${user.username}/submissions`, m.flaky_gross_marlin_evoke())}
				{@render link(`/request`, m.bulk_request_list_title())}
				{@render link(`/request/new`, `> ${m.muddy_tough_swan_view()}`)}
				{@render link(`/settings`, m.orange_born_seal_ascend())}
				<li class="mt-4">
					<form method="POST" action="/logout">
						<button
							type="submit"
							class="w-full cursor-pointer border-none bg-transparent py-0.5 text-left text-base text-[inherit] no-underline md:p-0 md:text-sm"
							onclick={closeSidebar}
						>
							{m.best_front_swallow_play()}
						</button>
					</form>
				</li>
			{/if}
		</ul>
	</div>
	{#if hasUserLevel(user?.level, Levels.Editor)}
		<div
			class="md:border-otodb-content-faint md:bg-otodb-bg-faint/75 mt-4 md:mt-0 md:border md:px-3 md:py-2"
		>
			<div class="border-otodb-content-faint mb-2 border-b text-xs">
				{m.these_bold_gorilla_flip()}
			</div>
			<ul class="mt-2 list-none space-y-2 md:mt-0 md:space-y-0.5">
				{@render link('/moderation', m.minor_inner_lynx_adapt())}
				{@render link('/tag/alias', m.front_maroon_hamster_urge())}
				{@render link('/work/merge', m.heroic_same_wasp_conquer())}
				{@render link('/wiki/editing_guidelines', m.arable_direct_cougar_win())}
			</ul>
		</div>
	{/if}
	{#if hasUserLevel(user?.level, Levels.Admin)}
		<div
			class="md:border-otodb-content-faint md:bg-otodb-bg-faint/75 mt-4 md:mt-0 md:border md:px-3 md:py-2"
		>
			<div class="border-otodb-content-faint mb-2 border-b text-xs">
				{m.mellow_pink_starfish_cuddle()}
			</div>
			<ul class="mt-2 list-none space-y-2 md:mt-0 md:space-y-0.5">
				<li>
					<a
						href="/admin"
						data-sveltekit-reload
						class="block py-0.5 text-base no-underline md:inline md:py-0 md:text-sm"
						onclick={closeSidebar}>{m.simple_few_sheep_lend()}</a
					>
				</li>
			</ul>
		</div>
	{/if}
	<div
		class="md:border-otodb-content-faint md:bg-otodb-bg-faint/75 mt-8 hidden md:mt-0 md:block md:border md:px-3 md:py-2"
	>
		<div class="border-otodb-content-faint mb-2 border-b text-xs">
			{m.white_helpful_lion_rise()}
		</div>
		<div class="flex justify-between">
			<span>{m.grand_merry_fly_succeed()}</span><span>{stats.works}</span>
		</div>
		<div class="flex justify-between">
			<span>{m.empty_legal_chicken_taste()}</span><span>{stats.tags}</span>
		</div>
		<div class="flex justify-between">
			<span>{m.grand_nice_pony_belong()}</span><span>{stats.songs}</span>
		</div>
		<div class="flex justify-between">
			<span>{m.stale_loose_squid_cut()}</span><span>{stats.lists}</span>
		</div>
	</div>
</nav>

<style>
	@media (min-width: 768px) {
		nav {
			max-height: calc(100dvh - var(--nav-top, 1rem) - 1rem);
			scrollbar-width: thin;
			scrollbar-color: var(--otodb-color-content-faint) transparent;
		}
	}
</style>
