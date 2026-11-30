# Frontend AGENTS.md

`frontend/` 配下を変更する際のルールと手順。
**UI・レイアウト・スタイルに関わる変更を行う場合は、必ず `.agents/skills/vpsdb-ui-design/SKILL.md` を先に読むこと。**

## 技術スタック

- **TypeScript** + **SvelteKit**（Svelte 5 Runes）
- **TailwindCSS v4**（テーマ定義は `src/app.css`、`src/themes.css`、`src/themes.json`）
- **i18n**: Paraglide（更新対象は `messages/ja.json` と `messages/en.json` のみ。`ko.json` / `zh-cn.json` は更新不要）
- **ランタイム / パッケージ管理**: Bun（Docker コンテナ内）

## Docker Desktop 環境でのコマンド実行

ホストに `bun` が入っていない環境では、Docker コンテナ経由で実行する（ホストに `bun` がある場合は直接 `bun run ...` でも可）。

> [!NOTE]
> ホスト側の `frontend/node_modules` は未インストール（または Windows 用）の場合があるため、単発 `docker run` で `format` / `lint` / `check` / `test` を実行する際は、`bun install --frozen-lockfile` 済みのコンテナを使うか、以下のように匿名ボリューム `-v /app/node_modules` で Linux 用 `node_modules` を分離して実行する。

本番ビルド全体の検証（`sync-schema`・`prepare`・`vite build` を Dockerfile 内で一括検証・最も手軽）:

```powershell
# リポジトリルートから実行
docker compose build frontend
```

フォーマット・リント・型チェック・テスト・Paraglide コンパイルの実行例（リポジトリルートから実行）:

```powershell
# format / lint / check / test / sync-schema
docker run --rm -v "${PWD}:/repo" -v /repo/frontend/node_modules -w /repo/frontend oven/bun sh -c "bun install --frozen-lockfile && bun run sync-schema && bun run format && bun run lint && bun run check"

# Paraglide i18n メッセージの再コンパイル（messages/*.json 変更時）
docker run --rm -v "${PWD}:/repo" -v /repo/frontend/node_modules -w /repo/frontend oven/bun sh -c "bun install --frozen-lockfile && bunx @inlang/paraglide-js compile --project ./project.inlang --outdir ./src/lib/paraglide"
```

## 変更時の必須チェック

フロントエンドのコードを変更したら、コミットや完了報告の前に以下がエラーなく通ることを確認する:

1. **Format**: `bun run format`（`oxfmt`）
2. **Lint**: `bun run lint`（`eslint`）
3. **Type check**: `bun run check`（`svelte-kit sync && svelte-check`）
4. `messages/*.json` を編集した場合は Paraglide コンパイルを実行する
5. 必要に応じて `docker compose build frontend` で本番ビルドが通ることを確認する

## コーディング・UI 規約

- `src/lib` 配下のインポートは常に `$lib/...` エイリアスを使う。
- Svelte 5 の Runes（`$props`, `$state`, `$derived`, `$effect`）を使い、レガシー記法を混ぜない。
- UI に表示するテキストはハードコードを避け、`messages/ja.json` と `messages/en.json` にキーを追加して `$lib/paraglide/messages.js`（`m.*()`）経由で表示する（`ko.json` / `zh-cn.json` の更新は不要）。
- UI のデザイン・余白・フォントサイズ・ボタンサイズ・既存コンポーネントの再利用ルールは `.agents/skills/vpsdb-ui-design/SKILL.md` に厳密に従う。
- Storybook ストーリーを書く場合は TypeScript（`*.stories.ts`）で書く。

## 編集禁止・境界

- `.env` を編集しない。
- `static/mockServiceWorker.js`、`src/lib/schema.ts`、`src/lib/paraglide/` の自動生成ファイルを手動で編集しない。
