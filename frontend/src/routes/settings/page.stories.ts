import type { Meta, StoryObj } from '@storybook/sveltekit';
import { http, HttpResponse } from 'msw';
import type { ComponentProps } from 'svelte';
import { m } from '$lib/paraglide/messages.js';
import { Levels, OAuthProvider, ThemePref, VideoPlatformPref } from '$lib/schema';
import Page from './+page.svelte';

const handlers = [http.post('*/api/user/prefs', () => new HttpResponse(null, { status: 200 }))];

const stats = { works: 1234, tags: 567, songs: 89, lists: 42 };

const head = { title: m.flat_small_kitten_race(), noindex: true };

const baseOAuth = {
	oauthConnections: null,
	oauthError: null,
	oauthConnected: null
};

const loggedInUser = {
	csrf: 'csrf-token',
	user_id: '1',
	username: 'member_user',
	level: Levels.Member,
	prefs: {
		THEME: ThemePref.Plain_Light,
		VIDEO_PLATFORM: VideoPlatformPref.Auto,
		PREFER_AUTHOR_UPLOAD: false
	},
	notifs_count: 0,
	notifs_nonsub_count: 0
};

const meta = {
	component: Page,
	args: {
		data: { user: null, stats, head, ...baseOAuth },
		form: undefined
	},
	parameters: {
		msw: { handlers }
	}
} satisfies Meta<ComponentProps<typeof Page>>;

export default meta;
type Story = StoryObj<ComponentProps<typeof Page>>;

export const Guest: Story = {};

export const LoggedIn: Story = {
	args: {
		data: { user: loggedInUser, stats, head, ...baseOAuth }
	}
};

export const LoggedInWithOAuth: Story = {
	args: {
		data: {
			user: loggedInUser,
			stats,
			head,
			oauthConnections: {
				enabled_providers: [OAuthProvider.google, OAuthProvider.discord],
				connected_providers: [OAuthProvider.discord],
				has_password: true,
				can_disconnect: true,
				is_restricted: false
			},
			oauthError: null,
			oauthConnected: null
		}
	}
};

export const LoggedInWithVideoPlatform: Story = {
	args: {
		data: {
			user: {
				...loggedInUser,
				prefs: {
					...loggedInUser.prefs,
					VIDEO_PLATFORM: VideoPlatformPref.YouTube,
					PREFER_AUTHOR_UPLOAD: true
				}
			},
			stats,
			head,
			...baseOAuth
		}
	}
};
