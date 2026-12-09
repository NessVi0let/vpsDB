<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { BulkRequestStatusNames, RequestActionNames } from '$lib/enums';
	import { hasUserLevel } from '$lib/enums/userLevel';
	import Pager from '$lib/Pager.svelte';
	import { m } from '$lib/paraglide/messages.js';
	import { Levels, Status } from '$lib/schema';
	import Section from '$lib/Section.svelte';
	import Time from '$lib/Time.svelte';

	let { data } = $props();

	const canCreate = $derived(hasUserLevel(data.user?.level, Levels.Member));

	const menuLinks = $derived([
		{ title: m.bulk_request_list_title(), pathname: 'request' },
		...(canCreate ? [{ title: m.muddy_tough_swan_view(), pathname: 'request/new' }] : [])
	]);

	const statusTabs: { key: Status | null; param: string | null; label: string }[] = [
		{ key: null, param: null, label: m.keen_soft_crow_relish() },
		{ key: Status.Pending, param: 'pending', label: m.bulk_status_pending() },
		{ key: Status.Approved, param: 'approved', label: m.bulk_status_approved() },
		{ key: Status.Delisted, param: 'delisted', label: m.bulk_status_delisted() }
	];

	const buildHref = (statusParam: string | null, mine: boolean) => {
		const entries: [string, string][] = [];
		if (statusParam) entries.push(['status', statusParam]);
		if (mine) entries.push(['mine', '1']);
		const qs = new URLSearchParams(entries).toString();
		return qs ? `/request?${qs}` : '/request';
	};

	const currentStatusParam = $derived(statusTabs.find((t) => t.key === data.status)?.param ?? null);

	const statusBadgeClass = (status: Status) => {
		switch (status) {
			case Status.Pending:
				return 'text-sky-600 font-bold';
			case Status.Approved:
				return 'text-green-600 font-bold';
			case Status.Delisted:
				return 'text-red-600 font-bold';
		}
	};
</script>

<Section title={m.bulk_request_list_title()} {menuLinks}>
	<div class="mb-4 flex flex-wrap items-center justify-between gap-4">
		<div class="flex flex-wrap gap-2">
			{#each statusTabs as tab (tab.param ?? 'all')}
				<a
					href={buildHref(tab.param, data.mine)}
					class={[
						'border px-3 py-1 no-underline',
						data.status === tab.key ? 'bg-otodb-content-primary text-otodb-bg-primary' : ''
					]}
				>
					{tab.label}
				</a>
			{/each}
		</div>

		{#if data.user}
			<label class="flex cursor-pointer items-center gap-2">
				<input
					type="checkbox"
					checked={data.mine}
					onchange={(e) => {
						void goto(buildHref(currentStatusParam, e.currentTarget.checked));
					}}
				/>
				<span>{m.bulk_request_filter_mine()}</span>
			</label>
		{/if}
	</div>

	{#if !data.results || data.results.items.length === 0}
		<p class="text-otodb-content-faint">{m.bulk_request_list_empty()}</p>
	{:else}
		<div class="overflow-x-auto">
			<table class="w-full">
				<thead>
					<tr>
						<th>{m.bulk_request_col_id()}</th>
						<th>{m.bulk_request_col_status()}</th>
						<th>{m.bulk_request_col_summary()}</th>
						<th>{m.bulk_request_col_requester()}</th>
						<th>{m.bulk_request_col_processor()}</th>
						<th>{m.bulk_request_col_created()}</th>
					</tr>
				</thead>
				<tbody>
					{#each data.results.items as item (item.id)}
						<tr>
							<td class="whitespace-nowrap">
								<a href="/request/{item.id}" class="font-bold">#{item.id}</a>
							</td>
							<td class="whitespace-nowrap">
								<span class={statusBadgeClass(item.status)}>
									{BulkRequestStatusNames[item.status]()}
								</span>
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
								{#if item.processed_by}
									<a href="/user/{item.processed_by.username}">{item.processed_by.username}</a>
								{:else}
									-
								{/if}
							</td>
							<td class="whitespace-nowrap">
								<Time date={item.created_at} format="relative" />
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>

		{#if data.results.count > data.batchSize}
			<Pager
				n_count={data.results.count}
				page_size={data.batchSize}
				base_url={page.url.toString()}
			/>
		{/if}
	{/if}
</Section>
