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
