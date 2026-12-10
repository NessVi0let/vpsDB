import { describe, expect, it } from 'vitest';
import {
	entity_to_shorthand,
	get_entity,
	renderMarkdown,
	string_link_entities
} from '$lib/markdown';
import { PostEntities } from '$lib/schema';

describe('markdown upload shorthand', () => {
	it('links u<id> and upload #<id> to /upload/<id>', () => {
		expect(renderMarkdown('確認してください: u123 と upload #456')).toBe(
			'<p>確認してください: <a href="/upload/123">u123</a> と <a href="/upload/456">upload #456</a></p>'
		);
		expect(renderMarkdown('U78 / Upload #90')).toBe(
			'<p><a href="/upload/78">u78</a> / <a href="/upload/90">upload #90</a></p>'
		);
	});

	it('does not match upload shorthand inside words, paths, or inline code', () => {
		expect(renderMarkdown('ubuntu24 u123a https://example.com/u123 `u123` `upload #456`')).toBe(
			'<p>ubuntu24 u123a <a href="https://example.com/u123">https://example.com/u123</a> <code>u123</code> <code>upload #456</code></p>'
		);
	});

	it('links upload shorthands in thread titles and resolves worksource entities', () => {
		expect(string_link_entities('統合提案 u42 (upload #99)')).toEqual([
			'統合提案 ',
			{ url: '/upload/42', text: 'u42' },
			' (',
			{ url: '/upload/99', text: 'upload #99' },
			')'
		]);
		expect(get_entity('u42')).toEqual({ entity: PostEntities.worksource, id: '42' });
		expect(get_entity('upload #99')).toEqual({ entity: PostEntities.worksource, id: '99' });
		expect(entity_to_shorthand(PostEntities.worksource, '42')).toBe('u42');
	});

	it('allows root-relative internal links', () => {
		expect(renderMarkdown('[アップロード](/upload/123)')).toBe(
			'<p><a href="/upload/123">アップロード</a></p>'
		);
	});
});

describe('markdown work chapter shorthand', () => {
	it('links w<id>.<chapter> and work #<id>.<chapter> to /work/<id>?chapter=<chapter>', () => {
		expect(renderMarkdown('参照: w111.2 と work #111.12 と w111')).toBe(
			'<p>参照: <a href="/work/111?chapter=2">w111.2</a> と <a href="/work/111?chapter=12">work #111.12</a> と <a href="/work/111">w111</a></p>'
		);
		expect(renderMarkdown('W42.3 / Work #42.10')).toBe(
			'<p><a href="/work/42?chapter=3">w42.3</a> / <a href="/work/42?chapter=10">work #42.10</a></p>'
		);
	});

	it('respects word boundaries, URLs, inline code, and trailing periods', () => {
		expect(
			renderMarkdown('aw111.2 w111.2a https://example.com/w111.2 `w111.2` `work #111.2` See w111.')
		).toBe(
			'<p>aw111.2 w111.2a <a href="https://example.com/w111.2">https://example.com/w111.2</a> <code>w111.2</code> <code>work #111.2</code> See <a href="/work/111">w111</a>.</p>'
		);
		expect(renderMarkdown('w111.0')).toBe('<p>w111.0</p>');
	});

	it('links work chapter shorthands in thread titles and resolves mediawork entities', () => {
		expect(string_link_entities('パート確認 w111.2 (work #111.3)')).toEqual([
			'パート確認 ',
			{ url: '/work/111?chapter=2', text: 'w111.2' },
			' (',
			{ url: '/work/111?chapter=3', text: 'work #111.3' },
			')'
		]);
		expect(get_entity('w111.2')).toEqual({ entity: PostEntities.mediawork, id: '111' });
		expect(get_entity('work #111.3')).toEqual({ entity: PostEntities.mediawork, id: '111' });
	});
});
