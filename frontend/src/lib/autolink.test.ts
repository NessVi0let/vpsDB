import { describe, expect, it } from 'vitest';
import { autolinkDescription, linkifyDescriptionForSave } from './autolink';

describe('autolink', () => {
	it('links Niconico video IDs and mylist references on save', () => {
		expect(linkifyDescriptionForSave('元動画→sm33333333 mylist/3333')).toBe(
			'元動画→<a href="https://www.nicovideo.jp/watch/sm33333333" rel="noopener noreferrer">sm33333333</a> <a href="https://www.nicovideo.jp/mylist/3333" rel="noopener noreferrer">mylist/3333</a>'
		);
	});

	it('caps Niconico video IDs at 9 digits when followed directly by more digits', () => {
		expect(linkifyDescriptionForSave('sm1111111115000再生ありがとうございます！')).toBe(
			'<a href="https://www.nicovideo.jp/watch/sm111111111" rel="noopener noreferrer">sm111111111</a>5000再生ありがとうございます！'
		);
		expect(linkifyDescriptionForSave('nm1234567890再生 / so987654321999')).toBe(
			'<a href="https://www.nicovideo.jp/watch/nm123456789" rel="noopener noreferrer">nm123456789</a>0再生 / <a href="https://www.nicovideo.jp/watch/so987654321" rel="noopener noreferrer">so987654321</a>999'
		);
		expect(linkifyDescriptionForSave('mylist/1234567895000再生')).toBe(
			'<a href="https://www.nicovideo.jp/mylist/123456789" rel="noopener noreferrer">mylist/123456789</a>5000再生'
		);
	});

	it('still links 1-8 digit IDs and ignores alphanumeric identifiers', () => {
		expect(linkifyDescriptionForSave('前作sm1234567です / sm12345678再生')).toBe(
			'前作<a href="https://www.nicovideo.jp/watch/sm1234567" rel="noopener noreferrer">sm1234567</a>です / <a href="https://www.nicovideo.jp/watch/sm12345678" rel="noopener noreferrer">sm12345678</a>再生'
		);
		expect(linkifyDescriptionForSave('sm123abc sm123456789abc mylist/123abc foo_sm12345678')).toBe(
			'sm123abc sm123456789abc mylist/123abc foo_sm12345678'
		);
	});

	it('stops URLs before Japanese/non-ASCII text across all vpsDB platforms', () => {
		expect(
			linkifyDescriptionForSave(
				'https://youtu.be/dQw4w9WgXcQ元動画はこちらhttps://www.youtube.com/watch?v=abcdef12345&t=30s次はこちら'
			)
		).toBe(
			'<a href="https://youtu.be/dQw4w9WgXcQ" rel="noopener noreferrer">https://youtu.be/dQw4w9WgXcQ</a>元動画はこちら<a href="https://www.youtube.com/watch?v=abcdef12345&#x26;t=30s" rel="noopener noreferrer">https://www.youtube.com/watch?v=abcdef12345&#x26;t=30s</a>次はこちら'
		);

		const platformCases = [
			'https://www.nicovideo.jp/watch/sm11111111',
			'https://www.bilibili.com/video/BV1xx411c7mD/?p=2',
			'https://soundcloud.com/artist-name/track-name',
			'https://x.com/user_name/status/1234567890?s=20',
			'https://www.acfun.cn/v/ac12345678',
			'https://otomad.site/notes/9x8y7z',
			'https://v.qq.com/x/page/z0167ls3v86.html?vuid24=abc%3D%3D'
		];
		for (const url of platformCases) {
			expect(linkifyDescriptionForSave(`本家→${url}ありがとう`)).toBe(
				`本家→<a href="${url}" rel="noopener noreferrer">${url}</a>ありがとう`
			);
		}
	});

	it('splits directly glued URLs while keeping Wayback Machine and trailing brackets clean', () => {
		expect(
			linkifyDescriptionForSave('https://youtu.be/dQw4w9WgXcQhttps://twitter.com/user/status/12345')
		).toBe(
			'<a href="https://youtu.be/dQw4w9WgXcQ" rel="noopener noreferrer">https://youtu.be/dQw4w9WgXcQ</a><a href="https://twitter.com/user/status/12345" rel="noopener noreferrer">https://twitter.com/user/status/12345</a>'
		);

		expect(linkifyDescriptionForSave('https://example.comhttps://otomad.site/@creator(作者)')).toBe(
			'<a href="https://example.com" rel="noopener noreferrer">https://example.com</a><a href="https://otomad.site/@creator" rel="noopener noreferrer">https://otomad.site/@creator</a>(作者)'
		);

		expect(
			linkifyDescriptionForSave(
				'https://web.archive.org/web/20200101000000/https://www.nicovideo.jp/watch/sm11111111元動画'
			)
		).toBe(
			'<a href="https://web.archive.org/web/20200101000000/https://www.nicovideo.jp/watch/sm11111111" rel="noopener noreferrer">https://web.archive.org/web/20200101000000/https://www.nicovideo.jp/watch/sm11111111</a>元動画'
		);

		expect(linkifyDescriptionForSave('sm11111111https://youtu.be/dQw4w9WgXcQ')).toBe(
			'<a href="https://www.nicovideo.jp/watch/sm11111111" rel="noopener noreferrer">sm11111111</a><a href="https://youtu.be/dQw4w9WgXcQ" rel="noopener noreferrer">https://youtu.be/dQw4w9WgXcQ</a>'
		);
	});

	it('preserves existing links and opens rendered autolinks in a new tab', () => {
		const alreadyLinked =
			'<a href="https://www.nicovideo.jp/watch/sm11111111" rel="noopener noreferrer">sm11111111</a>5000再生';
		expect(linkifyDescriptionForSave(alreadyLinked)).toBe(alreadyLinked);
		expect(autolinkDescription('https://youtu.be/dQw4w9WgXcQ元動画sm1111111115000再生')).toBe(
			'<a href="https://youtu.be/dQw4w9WgXcQ" target="_blank" rel="noopener noreferrer">https://youtu.be/dQw4w9WgXcQ</a>元動画<a href="https://www.nicovideo.jp/watch/sm111111111" target="_blank" rel="noopener noreferrer">sm111111111</a>5000再生'
		);
	});
});
