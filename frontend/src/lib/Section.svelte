<script lang="ts">
	import { page } from '$app/state';
	import DisplayText from '$lib/DisplayText.svelte';
	import { m } from '$lib/paraglide/messages';
	let {
		title = undefined,
		type = undefined,
		children,
		menuLinks = null,
		href = undefined
	} = $props();
</script>

{#snippet render_title()}
	{#if typeof title === 'function'}
		{@render title()}
	{:else}
		<DisplayText value={title} />
	{/if}
{/snippet}

<div class="section-box relative mb-4 min-w-0">
	{#if menuLinks && menuLinks.length > 0}
		<menu
			class="section-menu relative z-1 mb-[-1px] max-w-full overflow-x-auto md:absolute md:right-0 md:bottom-[calc(100%-1px)] md:mb-0"
		>
			<ul class="flex w-max min-w-full list-none justify-end gap-1.5 sm:gap-2">
				{#each menuLinks as { pathname, title, current }, i (i)}
					<li
						aria-current={current ?? page.url.pathname.endsWith(encodeURI(pathname))}
						class="bg-otodb-bg-faint/75 border-otodb-content-faint group relative shrink-0 border px-2 py-0.5 whitespace-nowrap md:py-0"
					>
						<a href="/{pathname}" class="no-underline group-aria-current:pointer-events-none"
							>{title}</a
						>
					</li>
				{/each}
			</ul>
		</menu>
	{/if}

	<section
		class="bg-otodb-bg-faint/75 border-otodb-content-faint relative w-full min-w-0 border px-3 pt-3 pb-5 sm:px-5 sm:pb-6"
	>
		<h1 class="mb-2 text-xl font-bold wrap-anywhere sm:text-2xl">
			{#if href}
				<a {href}>
					{#if type}{m.mild_loud_shad_enchant({
							type,
							name: ''
						})}{/if}{@render render_title()}
				</a>
			{:else}
				{#if type}{m.mild_loud_shad_enchant({ type, name: '' })}{/if}{@render render_title()}
			{/if}
		</h1>

		{@render children()}
	</section>
</div>

<style>
	.section-menu {
		scrollbar-width: thin;
	}

	li[aria-current='true'] {
		border-bottom-color: var(--otodb-color-bg-faint);
		background-color: var(--otodb-color-bg-faint);
	}

	@media (min-width: 768px) {
		.section-box:not(:first-child):has(> .section-menu) {
			margin-top: 2.25rem;
		}
	}
</style>
