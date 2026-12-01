<script lang="ts">
	import Section from '$lib/Section.svelte';
	import { m } from '$lib/paraglide/messages.js';
	import { dirtyEnhance } from '$lib/dirty';
	import { enumValues, PlatformNames } from '$lib/enums';
	import { hasUserLevel } from '$lib/enums/userLevel.js';
	import { formatTimeMs } from '$lib/ExternalEmbed/segmentController';
	import { Levels, Platform } from '$lib/schema.js';

	let { data, form } = $props();
	let isUnavailable = $derived(!!data.unavailable_source || !!form?.durationError);

	const formatDuration = (sec: number | null | undefined) =>
		sec != null ? formatTimeMs(sec * 1000) : '';
</script>

<Section title={data.head.title}>
	{#if !data.unavailable_source}
		<p>{m.mild_loud_shad_enchant({ type: m.fit_noble_niklas_build(), name: '' })}</p>
		<ul>
			{#each enumValues(Platform) as platform, i (i)}
				<li>{PlatformNames[platform]}</li>
			{/each}
		</ul>
	{/if}
	<form method="POST" use:dirtyEnhance class="mt-4">
		<table>
			<tbody>
				{#if !data.unavailable_source}
					<tr>
						<th class="w-min whitespace-nowrap">
							<label for="url">URL</label>
						</th>
						<td class="w-full">
							<input
								required
								type="text"
								name="url"
								value={form?.url ?? data.link ?? ''}
								class="w-full"
							/>
						</td>
					</tr>
					<tr>
						<th class="w-min whitespace-nowrap">
							<label>{m.watery_fuzzy_fireant_thrive()}</label>
						</th>
						<td class="flex w-full gap-4">
							<label>
								<input
									type="radio"
									name="origin"
									value="true"
									required
									checked={form?.origin === true}
								/>
								{m.broad_large_squid_zoom()}
							</label>
							<label>
								<input
									type="radio"
									name="origin"
									value="false"
									required
									checked={form?.origin === false}
								/>
								{m.great_lucky_goldfish_sail()}
							</label>
						</td>
					</tr>
					{#if hasUserLevel(data.user?.level, Levels.Editor)}
						<tr>
							<th class="w-min whitespace-nowrap">
								{m.that_large_mare_ascend()}
							</th>
							<td class="flex w-full gap-4">
								<label>
									<input
										type="radio"
										name="isUnavailable"
										bind:group={isUnavailable}
										value={true}
									/>
									{m.broad_large_squid_zoom()}
								</label>
								<label>
									<input
										type="radio"
										name="isUnavailable"
										bind:group={isUnavailable}
										value={false}
									/>
									{m.great_lucky_goldfish_sail()}
								</label>
							</td>
						</tr>
					{/if}
				{/if}
				{#if isUnavailable}
					<tr>
						<th><label for="manual_title">{m.large_factual_octopus_exhale()}</label></th>
						<td>
							<input
								type="text"
								id="manual_title"
								name="manual_title"
								class="w-full"
								value={form?.manual_title ?? data.unavailable_source?.title ?? ''}
							/>
						</td>
					</tr>
					<tr>
						<th><label for="manual_description">{m.clear_lucky_peacock_pick()}</label></th>
						<td
							><textarea
								id="manual_description"
								name="manual_description"
								class="w-full"
								rows="3"
								value={form?.manual_description ?? data.unavailable_source?.description ?? ''}
							></textarea></td
						>
					</tr>
					<tr>
						<th><label for="manual_uploader_id">{m.vivid_still_bumblebee_explore()}</label></th>
						<td
							><input
								type="text"
								id="manual_uploader_id"
								name="manual_uploader_id"
								class="w-full"
								value={form?.manual_uploader_id ?? data.unavailable_source?.uploader_id ?? ''}
							/></td
						>
					</tr>
					<tr>
						<th><label for="manual_thumbnail_url">{m.heroic_ideal_orangutan_aid()}</label></th>
						<td
							><input
								type="url"
								id="manual_thumbnail_url"
								name="manual_thumbnail_url"
								class="w-full"
								value={form?.manual_thumbnail_url ?? data.unavailable_source?.thumbnail ?? ''}
							/></td
						>
					</tr>
					<tr>
						<th><label for="manual_width">{m.big_dry_seahorse_succeed()}</label></th>
						<td>
							<input
								type="number"
								id="manual_width"
								name="manual_width"
								min="0"
								placeholder={m.home_yummy_eel_scold()}
								value={form?.manual_width ?? data.unavailable_source?.work_width ?? ''}
							/>
							x
							<input
								type="number"
								id="manual_height"
								name="manual_height"
								min="0"
								placeholder={m.legal_strong_ladybug_fade()}
								value={form?.manual_height ?? data.unavailable_source?.work_height ?? ''}
							/>
						</td>
					</tr>
					<tr>
						<th><label for="manual_duration">{m.nice_tense_mule_grasp()}</label></th>
						<td>
							<input
								type="text"
								id="manual_duration"
								name="manual_duration"
								inputmode="numeric"
								placeholder="0:00"
								value={form?.manual_duration ??
									formatDuration(data.unavailable_source?.work_duration)}
							/>
							{#if form?.durationError}
								<p class="mt-1 text-xs text-red-600">{form.durationError}</p>
							{/if}
						</td>
					</tr>
					<tr>
						<th><label for="manual_date">{m.super_agent_pigeon_aim()}</label></th>
						<td
							><input
								type="date"
								id="manual_date"
								name="manual_date"
								value={form?.manual_date ?? data.unavailable_source?.published_date ?? ''}
							/></td
						>
					</tr>
				{/if}
			</tbody>
		</table>
		<input class="mt-4" type="submit" />
	</form>
</Section>
