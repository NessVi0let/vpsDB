import type { Meta, StoryObj } from '@storybook/sveltekit';
import { http, HttpResponse } from 'msw';
import type { ComponentProps } from 'svelte';
import { m } from '$lib/paraglide/messages.js';
import { ErrorCode, OAuthProvider } from '$lib/schema';
import Page from './+page.svelte';

const handlers = [http.post('*/api/auth/login', () => HttpResponse.json({}))];

const stats = { works: 1234, tags: 567, songs: 89, lists: 42 };
const head = { title: m.inner_stale_anteater_walk(), noindex: true };
const baseData = {
	user: null,
	stats,
	head,
	oauthProviders: [] as OAuthProvider[],
	oauthError: null as string | null,
	from: ''
};

const meta = {
	component: Page,
	args: {
		data: baseData,
		form: undefined
	},
	parameters: {
		msw: { handlers }
	}
} satisfies Meta<ComponentProps<typeof Page>>;

export default meta;
type Story = StoryObj<ComponentProps<typeof Page>>;

export const Default: Story = {};

export const WithOAuthProviders: Story = {
	args: {
		data: {
			...baseData,
			oauthProviders: [OAuthProvider.google, OAuthProvider.discord]
		}
	}
};

// Mirrors the `fail(400, { username, missing: true })` branch in `+page.server.ts`'s
// `actions.login`, which the page's own `$effect` turns into an "All fields are
// required." toast.
export const MissingFields: Story = {
	args: {
		form: { username: 'member_user', missing: true } as ComponentProps<typeof Page>['form']
	}
};

// Mirrors the `apiFail(apiError, { username })` branch (e.g. a `Login_Failed` API
// error). The page does not render or toast this shape directly today, so this story
// intentionally looks identical to `Default` visually — it exists to document/lock in
// the actual `form` shape the server action returns on a failed login attempt.
export const LoginFailed: Story = {
	args: {
		form: {
			failed: true,
			code: ErrorCode.Login_Failed,
			errorData: {},
			username: 'member_user'
		}
	}
};
