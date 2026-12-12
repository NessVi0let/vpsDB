<script lang="ts">
	import { PUBLIC_OTODB_HASH } from '$env/static/public';
	import { currentVersion, versions } from '$lib/enums/version';
	import { m } from '$lib/paraglide/messages.js';
	import type { ClassValue } from 'svelte/elements';

	let {
		user,
		...props
	}: {
		user: null | { username: string };
		class?: ClassValue;
	} = $props();
</script>

<footer class={props.class}>
	<div class="footer-left"></div>

	<div class="footer-center">
		<span>
			{m.mild_loud_shad_enchant({
				type: 'vpsDB',
				name: m.glad_born_mouse_taste()
			})}
			{versions[currentVersion].name}
			{#if PUBLIC_OTODB_HASH}
				- <span>{PUBLIC_OTODB_HASH}</span>
			{/if}
		</span>
		<div class="social-links">
			<span><a href="/wiki/terms">{m.terms_of_service()}</a></span>
			<span> / <a href="/wiki/privacy">{m.privacy_policy()}</a></span>
		</div>
		<div class="social-links">
			<span
				>vpsDB は <a href="https://github.com/otoDB/otoDB" target="_blank" rel="noopener noreferrer"
					>otoDB</a
				> のフォークです</span
			>
			<span>
				/ <a href="https://github.com/NessVi0let/vpsDB" target="_blank" rel="noopener noreferrer"
					>ソースコード (GitHub)</a
				></span
			>
			<span>
				/ <a
					href="https://github.com/NessVi0let/vpsDB/blob/master/LICENSE"
					target="_blank"
					rel="noopener noreferrer">AGPL-3.0</a
				></span
			>
		</div>
	</div>

	<div class="footer-right flex items-center"><!-- 言語切り替え一時無効化 --></div>
</footer>

<style>
	footer {
		display: flex;
		width: 100%;
		justify-content: space-between;
		align-items: center;
		margin-bottom: 2rem;
	}

	.footer-left,
	.footer-right {
		display: none;
	}

	.footer-center {
		flex: 1;
		display: flex;
		flex-direction: column;
		align-items: center;
		text-align: center;
		gap: 0.5rem;
		padding: 0 0.5rem;
	}

	@media (min-width: 768px) {
		.footer-left,
		.footer-right {
			display: flex;
			flex: 1;
		}
		.footer-center {
			flex: 3;
			padding: 0;
		}
	}

	.footer-right {
		justify-content: flex-end;
	}

	.social-links {
		overflow-wrap: break-word;
	}

	.social-links a {
		border-bottom: 1px dotted var(--otodb-color-content-primary);
		text-decoration: none;
		color: inherit;
		white-space: nowrap;
	}

	.social-links a:hover {
		opacity: 0.7;
	}
</style>
