<script lang="ts">
	import { buildEntityRoutes } from '$lib/enums.js';
	import Icon from '$lib/Icon/Icon.svelte';
	import { routeNames } from '$lib/enums/route.js';
	import { m } from '$lib/paraglide/messages.js';
	import Section from '$lib/Section.svelte';
	import Time from '$lib/Time.svelte';
	import WorkCard from '$lib/WorkCard.svelte';
	import { ParaglideMessage } from '@inlang/paraglide-js-svelte';

	let { data } = $props();
</script>

<Section title={m.fine_late_chicken_quiz()}>
	<p>{m.silly_main_reindeer_chop()}</p>
	<ul>
		<li><a href="/wiki/about">{m.noble_fine_iguana_pull()}</a></li>
		{#if data.user}
			<li><a href="/wiki/editing_guidelines">{m.arable_direct_cougar_win()}</a></li>
		{/if}
		<li><a href="/wiki/terms">{m.terms_of_service()}</a></li>
		<li><a href="/wiki/privacy">{m.privacy_policy()}</a></li>
	</ul>
</Section>

<div
	class="grid grid-cols-[repeat(auto-fill,minmax(max(calc(50%-var(--spacing)*2),min(100%,576px)),1fr))] gap-x-4"
>
	<Section title={m.fuzzy_chunky_niklas_peek()} href="/work/random">
		<div
			class="grid grid-cols-[repeat(auto-fill,minmax(max(12rem,(100%-2rem)/3),1fr))] gap-x-4 gap-y-4"
		>
			{#each data.random as w, i (i)}
				<WorkCard work={w} />
			{/each}
		</div>
	</Section>

	<Section title={m.big_long_squirrel_kiss()} href="/work">
		<div
			class="grid grid-cols-[repeat(auto-fill,minmax(max(12rem,(100%-2rem)/3),1fr))] gap-x-4 gap-y-4"
		>
			{#each data.recent as w, i (i)}
				<WorkCard work={w} />
			{/each}
		</div>
	</Section>

	<Section title={m.sea_cute_beaver_file()} href="/revision">
		<div class="overflow-x-auto">
			<table class="w-full min-w-[420px]">
				<tbody>
					{#each data.changes.items as r, i (i)}
						<tr
							><td class="whitespace-nowrap"><a href="/revision/{r.id}">#{r.id}</a> </td><td
								class="whitespace-nowrap"
								>{typeof r.route === 'number' ? routeNames[r.route]() : ''}</td
							><td class="wrap-anywhere"
								>{#if r.first_entity}<a
										href={buildEntityRoutes(r.first_entity.entity, r.first_entity.id)}
										>{r.first_entity.id}</a
									>{#if r.n_ent > 1}{m.mellow_brave_marten_gather({
											count: r.n_ent - 1
										})}{/if}{/if}</td
							><td class="whitespace-nowrap"
								><Time format="relative" date={r.date} />
								<ParaglideMessage message={m.noble_tidy_boar_lock} inputs={{}}
									>{#snippet content()}{#if r.user}<a href="/user/{r.user}">{r.user}</a
											>{:else}{m.this_late_gadfly_sail()}{/if}{/snippet}</ParaglideMessage
								></td
							></tr
						>
					{/each}
				</tbody>
			</table>
		</div>
		<div class="mt-2 text-right">
			<a href="/revision">{m.fresh_deft_warbler_edit()}</a>
		</div>
	</Section>

	<Section title={m.curly_fuzzy_turkey_launch()} href="/thread/overview">
		<div class="overflow-x-auto">
			<table class="w-full min-w-[360px]">
				<tbody>
					{#each data.posts.items as p, i (i)}
						<tr>
							<td class="w-6 text-center">
								{#if p.closed_at}
									<Icon key="thread-closed" class="mx-auto block size-4" />
								{:else}
									<Icon key="thread-opened" class="mx-auto block size-4" />
								{/if}
							</td>
							<td class="wrap-anywhere"><a href="/thread/{p.id}">{p.title}</a></td>
							<td class="whitespace-nowrap"
								><Time format="relative" date={p.modified} />
								<ParaglideMessage message={m.noble_tidy_boar_lock} inputs={{}}
									>{#snippet content()}<a href="/user/{p.last_post_by}">{p.last_post_by}</a
										>{/snippet}</ParaglideMessage
								></td
							>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
		<div class="mt-2 text-right">
			<a href="/thread/overview">{m.fresh_deft_warbler_edit()}</a>
		</div>
	</Section>
</div>
