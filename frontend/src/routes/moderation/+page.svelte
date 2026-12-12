<script lang="ts">
	import WorkCard from '$lib/WorkCard.svelte';
	import Pager from '$lib/Pager.svelte';
	import Time from '$lib/Time.svelte';
	import { page } from '$app/state';
	import { invalidateAll } from '$app/navigation';
	import client from '$lib/api';
	import { dirtyClick } from '$lib/dirty';
	import { RequestActionNames } from '$lib/enums';
	import { m } from '$lib/paraglide/messages.js';

	let { data } = $props();

	const tabs: { key: typeof data.tab; label: string; count: number }[] = $derived([
		{
			key: 'all',
			label: m.keen_soft_crow_relish(),
			count: data.counts[0] + data.counts[1] + data.counts[2]
		},
		{ key: 'pending', label: m.such_actual_okapi_dare(), count: data.counts[0] },
		{ key: 'flagged', label: m.tangy_busy_liger_burn(), count: data.counts[1] },
		{ key: 'appealed', label: m.brief_flat_bullock_dance(), count: data.counts[2] },
		{ key: 'sources', label: m.suave_gray_stork_type(), count: data.counts[3] },
		{
			key: 'requests',
			label: m.bulk_request_list_title(),
			count: data.pendingRequestCount
		}
	]);

	const approveSource = async (sourceId: string) => {
		const { error } = await client.POST('/api/upload/approve', {
			params: { query: { source_id: sourceId } }
		});
		if (error) return;
		await invalidateAll();
	};

	const rejectSource = async (sourceId: string) => {
		const reason = prompt(m.honest_tangy_butterfly_dream());
		if (!reason?.trim()) {
			alert(m.fun_bland_llama_twirl({ thing: m.honest_tangy_butterfly_dream() }));
			return;
		}
		const { error } = await client.POST('/api/upload/reject', {
			params: { query: { source_id: sourceId, reason } }
		});
		if (error) return;
		await invalidateAll();
	};
</script>

<div class="mb-4 flex flex-wrap gap-2">
	{#each tabs as tab (tab.key)}
		<a
			href="?tab={tab.key}"
			class={[
				'border px-3 py-1',
				data.tab === tab.key ? 'bg-otodb-content-primary text-otodb-bg-primary' : ''
			]}
		>
			{tab.label}{m.great_clean_beaver_amuse()}{m.awful_house_liger_expand({ content: tab.count })}
		</a>
	{/each}
</div>

{#if data.tab === 'requests' && data.requests}
	{#if data.requests.items.length === 0}
		<p>{m.bulk_request_list_empty()}</p>
	{:else}
		<div class="overflow-x-auto">
			<table class="w-full">
				<thead>
					<tr>
						<th>{m.bulk_request_col_id()}</th>
						<th>{m.bulk_request_col_summary()}</th>
						<th>{m.bulk_request_col_requester()}</th>
						<th>{m.bulk_request_col_created()}</th>
					</tr>
				</thead>
				<tbody>
					{#each data.requests.items as item (item.id)}
						<tr>
							<td class="whitespace-nowrap">
								<a href="/request/{item.id}" class="font-bold">#{item.id}</a>
							</td>
							<td>
								<div class="flex flex-wrap items-center gap-x-2 gap-y-1">
									<a href="/request/{item.id}">
										{m.bulk_request_item_count({ count: item.item_count })}
									</a>
									<span class="text-otodb-content-faint">
										({item.commands.map((cmd) => RequestActionNames[cmd]()).join(' / ')})
									</span>
								</div>
								{#if item.description}
									<p class="text-otodb-content-faint mt-1 line-clamp-2 text-sm">
										{item.description}
									</p>
								{/if}
							</td>
							<td class="whitespace-nowrap">
								<a href="/user/{item.user.username}">{item.user.username}</a>
							</td>
							<td class="whitespace-nowrap">
								<Time date={item.created_at} format="relative" />
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
		{#if data.requests.count > data.batchSize}
			<Pager
				n_count={data.requests.count}
				page_size={data.batchSize}
				base_url={page.url.toString()}
			/>
		{/if}
	{/if}
{:else if data.tab === 'sources' && data.sources}
	{#if data.sources.items.length === 0}
		<p>{m.proud_orange_parrot_amuse()}</p>
	{:else}
		<div class="overflow-x-auto">
			<table class="w-full">
				<thead>
					<tr>
						<th>{m.extra_brave_tapir_skip()}</th>
						<th>{m.grand_merry_fly_succeed()}</th>
						<th>{m.each_born_quail_gleam()}</th>
						<th>{m.super_agent_pigeon_aim()}</th>
						<th>{m.mild_full_sloth_work()}</th>
					</tr>
				</thead>
				<tbody>
					{#each data.sources.items as source (source.id)}
						<tr>
							<td>
								<a href="/upload/{source.id}">
									{source.title || source.url}
								</a>
							</td>
							<td>
								{#if source.media}
									<a href="/work/{source.media}"
										>{source.media_title || `${m.grand_merry_fly_succeed()} #${source.media}`}</a
									>
								{:else}
									-
								{/if}
							</td>
							<td><a href="/user/{source.added_by.username}">{source.added_by.username}</a></td>
							<td>{source.published_date ?? '-'}</td>
							<td class="flex gap-2">
								<button
									class="border px-2 py-0.5"
									{@attach dirtyClick(() => approveSource(source.id))}
								>
									{m.lucky_bold_hornet_push()}
								</button>
								<button
									class="border px-2 py-0.5"
									{@attach dirtyClick(() => rejectSource(source.id))}
								>
									{m.alive_blue_marlin_push()}
								</button>
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
		{#if data.sources.count}
			<Pager
				n_count={data.sources.count}
				page_size={data.batchSize}
				base_url={page.url.toString()}
			/>
		{/if}
	{/if}
{:else if data.queue}
	{#if data.queue.items.length === 0}
		<p>{m.elegant_these_chicken_bless()}</p>
	{:else}
		<div class="grid grid-cols-[repeat(auto-fill,minmax(192px,1fr))] gap-x-4 gap-y-4">
			{#each data.queue.items as work (work.id)}
				<WorkCard {work} />
			{/each}
		</div>
		{#if data.queue.count}
			<Pager n_count={data.queue.count} page_size={data.batchSize} base_url={page.url.toString()} />
		{/if}
	{/if}
{/if}
