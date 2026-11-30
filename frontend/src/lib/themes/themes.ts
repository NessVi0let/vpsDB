import { m } from '$lib/paraglide/messages';
import previewPlainDark from '$lib/themes/plain-dark.svg';
import previewPlainLight from '$lib/themes/plain-light.svg';
import previewDefault from '$lib/themes/default.svg';
import { ThemePref } from '$lib/schema';

export const themes: Record<ThemePref, { key: string; nameFn: () => string; preview: string }> = {
	[ThemePref.Default]: {
		key: 'default',
		nameFn: m.grassy_noble_walrus_wish,
		preview: previewDefault
	},
	[ThemePref.Plain_Dark]: {
		key: 'plain-dark',
		nameFn: m.hazy_calm_otter_dream,
		preview: previewPlainDark
	},
	[ThemePref.Plain_Light]: {
		key: 'plain-light',
		nameFn: m.misty_plain_finch_glow,
		preview: previewPlainLight
	},
	[ThemePref.Aniki]: {
		key: 'aniki',
		nameFn: m.next_ago_opossum_swim,
		preview: previewDefault
	},
	[ThemePref.otogroove]: {
		key: 'otogroove',
		nameFn: () => 'otogroove',
		preview: previewDefault
	},
	[ThemePref.Retro_Voyage]: {
		key: 'retro-voyage',
		nameFn: m.tiny_plane_ape_pull,
		preview: previewDefault
	},
	[ThemePref.SORIMIX]: {
		key: 'sorimix',
		nameFn: m.mean_zesty_ray_savor,
		preview: previewDefault
	},
	[ThemePref.Re_Sample]: {
		key: 'resample',
		nameFn: () => 'Re:Sample',
		preview: previewDefault
	}
};

export const themeDisplayOrder: ThemePref[] = [
	ThemePref.Default,
	ThemePref.Plain_Dark,
	ThemePref.Plain_Light
];
