import type { Meta, StoryObj } from '@storybook/sveltekit';
import type { ComponentProps } from 'svelte';
import { m } from '$lib/paraglide/messages.js';
import { Status, WorkTagCategory } from '$lib/schema';
import Page from './+page.svelte';

const mediaTag = {
	id: '1',
	lang_prefs: [],
	aliased_to: null,
	name: 'Example Media Tag',
	slug: 'example-media-tag',
	category: WorkTagCategory.Media,
	deprecated: false,
	sample: false,
	creator_roles: null
};

const songTag = {
	id: '2',
	lang_prefs: [],
	aliased_to: null,
	name: 'Example Song Tag',
	slug: 'example-song-tag',
	category: WorkTagCategory.Song,
	deprecated: false,
	sample: false,
	creator_roles: null
};

const ordinals = [
	'One',
	'Two',
	'Three',
	'Four',
	'Five',
	'Six',
	'Seven',
	'Eight',
	'Nine',
	'Ten',
	'Eleven',
	'Twelve',
	'Thirteen',
	'Fourteen',
	'Fifteen',
	'Sixteen',
	'Seventeen',
	'Eighteen'
];

const sampleWorks = ordinals.map((ordinal, i) => ({
	id: `${i + 1}`,
	tags: i % 3 === 0 ? [] : i % 3 === 1 ? [mediaTag] : [mediaTag, songTag],
	thumbnail: null,
	status: i % 5 === 0 ? Status.Pending : Status.Approved,
	title: `Example Work ${ordinal}`
}));

const links = [
	{ pathname: 'work', title: 'Works' },
	{ pathname: 'tag', title: 'Tags' },
	{ pathname: 'song', title: 'Songs' },
	{ pathname: 'song_attribute', title: 'Song Attributes' },
	{ pathname: 'list', title: 'Lists' }
];

const baseData = {
	user: null,
	stats: { works: 1234, tags: 567, songs: 89, lists: 42 },
	links,
	query: '',
	query_tags: '',
	sort: 'submitted' as 'submitted' | 'published',
	dir: 'desc' as 'desc' | 'asc',
	published_from: '',
	published_to: '',
	published_md: '',
	date_mode: 'range' as 'range' | 'pinpoint',
	origin: '' as '' | 'author' | 'reupload',
	include_tags: [] as string[],
	exclude_tags: [] as string[],
	filter_tag_meta: {} as Record<
		string,
		{
			name: string;
			slug: string;
			category: WorkTagCategory;
			lang_prefs: { lang: number; tag: string; slug: string }[];
		}
	>,
	results: { items: sampleWorks, count: sampleWorks.length },
	batch_size: 18,
	head: {
		title: m.mild_loud_shad_enchant({
			type: m.mean_top_antelope_love(),
			name: m.grand_merry_fly_succeed()
		}),
		canonicalParams: ['tags', 'page'],
		noindex: false
	}
};

const meta = {
	component: Page,
	args: {
		data: baseData
	}
} satisfies Meta<ComponentProps<typeof Page>>;

export default meta;
type Story = StoryObj<ComponentProps<typeof Page>>;

export const Default: Story = {};

export const Empty: Story = {
	args: {
		data: {
			...baseData,
			results: { items: [], count: 0 }
		}
	}
};

export const SearchResults: Story = {
	args: {
		data: {
			...baseData,
			query: 'touhou',
			query_tags: 'touhou',
			results: { items: [sampleWorks[0]], count: 1 }
		}
	}
};

export const WithUiFilters: Story = {
	args: {
		data: {
			...baseData,
			sort: 'published',
			dir: 'asc',
			published_from: '2018',
			published_to: '2022',
			origin: 'author',
			include_tags: ['touhou', 'parody'],
			exclude_tags: ['reupload_tag'],
			filter_tag_meta: {
				touhou: {
					name: 'Touhou',
					slug: 'touhou',
					category: WorkTagCategory.Source,
					lang_prefs: []
				},
				parody: {
					name: 'Creator A',
					slug: 'parody',
					category: WorkTagCategory.Creator,
					lang_prefs: []
				},
				reupload_tag: {
					name: 'Bad Apple!!',
					slug: 'reupload_tag',
					category: WorkTagCategory.Song,
					lang_prefs: []
				}
			},
			results: { items: sampleWorks.slice(0, 6), count: 6 }
		}
	}
};

export const ManyPages: Story = {
	args: {
		data: {
			...baseData,
			results: { items: sampleWorks, count: 120 }
		}
	}
};
