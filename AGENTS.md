# AGENTS.md — vpsDB

vpsDB（**Vocal Percussion Showdown Database** / 日本語表記：**ボ対データベース**、otoDB フォーク、AGPL-3.0）向けのエージェント行動指針。

## プロジェクト名称・用語ルール

- **英語正式名称**: **vpsDB** = **Vocal Percussion Showdown Database**（※「Vocal Percussion Database」と略さないこと）
- **日本語表記**: **ボ対データベース**（「ボ対」は「ボイパ対決」の略称として一般的に用いられている語）

## 開発環境と前提

- **OS / ランタイム**: Windows + **Docker Desktop**（`docker`, `docker compose`）
- **開発エージェント**: **Google Antigravity**
- ホスト側には `bun`・`uv`・`jq` がインストールされていない前提で動くこと。
  - ビルド・起動・検証は原則 Docker 経由（`docker compose` / `docker run`）で行う。
  - JSON の読み取り・加工は PowerShell（`ConvertFrom-Json`）やホストの `node -e` など利用可能なツールを使う。

## リポジトリ構成とサブディレクトリのルール参照

Antigravity はリポジトリルートから実行されるため、サブディレクトリ配下の `AGENTS.md` は自動読み込みされない。対象領域のコードを変更する際は、**必ず対応するファイルを先に読むこと**:

- `frontend/` を変更するとき → `frontend/AGENTS.md` を読む。UI の追加・改修がある場合は **`.agents/skills/vpsdb-ui-design/SKILL.md`（`vpsdb-ui-design` スキル）を必ず参照**する。
- `backend/` を変更するとき → `backend/AGENTS.md` を読む。
- `browser-extension/` を変更するとき → `browser-extension/package.json` と周辺実装を確認する。

## UI 実装の基本原則（既存デザインとの統一）

新規機能や既存画面の改修で既存 UI と見た目がズレないようにするため、フロントエンド作業では以下を徹底する（詳細は `.agents/skills/vpsdb-ui-design/SKILL.md` を参照）:

1. **実装前に既存画面を読む**: 変更先または役割の近い既存コンポーネント・ページを 1〜2 個確認し、マークアップ構造とクラス構成を合わせる。
2. **文字とボタンを小さくしすぎない**: 本文・ラベル・入力・ボタンの標準サイズはデフォルト（`text-base` / 16px）。通常 UI やアクションボタンに安易な `text-xs` や極小パディング（`px-1.5 py-0.5` 等）を付けない。
3. **オブジェクト間の縦の余白を揃える**: セクション間（`<Section>` の `mb-4`）、区切り線（`<hr class="my-5" />`）、カード／ソース一覧（`gap-y-4`）、フォーム行やテーブル下の送信ボタン（`mt-2`〜`mt-4`）など、既存と同じ縦リズムを保つ。
4. **フラット＆シャープ＋テーマトークン**: タグチップ（`WorkTag`）以外に `rounded-*` や `shadow-*` を付けない。色は必ず `otodb-*` テーマトークン（または定義済みステータス色）を使い、色コードや `bg-gray-*` を直書きしない。
5. **既存コンポーネントを再利用する**: `Section`, `Banner`, `WorkCard`, `WorkTag`, `Pager`, `RelationEditor` など既存の共通コンポーネントを優先して使う。

## Docker 開発・検証フロー

- **全体のビルド・起動**: `docker compose up -d --build`
- **個別サービスのリビルド**: `docker compose build frontend` / `docker compose build backend`
- **API 変更時の連携**: `backend/` で API の入出力を変更したら `backend/openapi.json` を更新し、`frontend/` の型定義（`src/lib/schema.ts`）と整合させる。
- **ブラウザでの UI 確認**: 見た目の確認や既存画面との比較が必要な場合は、Docker で起動したローカル画面（`http://localhost:5173` 等）を Antigravity の `browser` サブエージェントで確認する。
- **Cloudflare Quick Tunnel の運用**:
  - **起動・停止は専用スクリプトを使う**: ユーザーから Quick Tunnel の起動／停止を依頼されたときは、生の `cloudflared` コマンドを直接叩かず、エージェント側で専用スクリプトを実行する。
    - 起動時: `pwsh -ExecutionPolicy Bypass -File .\scripts\start_tunnel.ps1`（デーモン実行し、`.env` / `backend` 同期・`gh-pages` ポータル更新の完了を確認して固定ポータル URL と一時 URL を案内する）。
    - 停止時: 起動中のバックグラウンドタスクがあれば停止したうえで `pwsh -ExecutionPolicy Bypass -File .\scripts\stop_tunnel.ps1` を実行し、`cloudflared` 停止・`gh-pages` の「停止中」表示反映・`.env` クリーンアップ・`backend` 再反映を確実に完了させる。
  - **稼働中の反映**: Quick Tunnel 稼働中にコンテナを更新する際は、先に `docker compose build <service>` でイメージを事前ビルドしてから `docker compose up -d --no-build <service>` で対象サービスのみ短時間で差し替える（`caddy` や `cloudflared` は不要に再起動しない）。
  - **停止時の自動クリーンアップ**: Quick Tunnel（`cloudflared`）のプロセスを停止したときは、**毎回自動で** `.env` の `OTODB_ALLOWED_HOSTS`・`OTODB_CSRF_TRUSTED_ORIGINS` から `*.trycloudflare.com` の URL／ホストを削除し、`docker compose up -d --no-build --no-deps backend` で `backend` コンテナへ反映する。

## 作業の進め方

- フロントエンド・バックエンドをまたぐ大きな変更や複数画面に及ぶ改修は、まず影響範囲と手順を整理してから実装に入る。
- 変更後は、対象領域のフォーマット・リント・型チェック・ビルド（`frontend/AGENTS.md`・`backend/AGENTS.md` 参照）でエラーがないことを確認する。

## Wiki ページ原文の作成ルール

ユーザーから vpsDB の Wiki ページ原文の作成を依頼されたときは、毎回以下を守って出力する:

- **ページ ID（スラッグ）とタイトルを同時に提案する**:
  - ページ ID（スラッグ）は既存ページ（`about`, `faq`, `editing_guidelines`, `search_syntax`, `markdown_syntax`）に揃えた **英語小文字スネークケース** で提案する。
  - タイトルは日本語案（必要に応じて英語案も）を併記する。
- **文章スタイル・構成（`markdown_syntax` 準拠）**:
  - 丁寧な「です・ます」調で、冒頭にページの目的・概要を簡潔にまとめる。
  - 水平線（`---`）と番号付き見出し（`## 1. ...`）で章立てし、一覧表・箇条書き・具体例・注意点（制限事項）を組み合わせて読みやすく整理する。
  - vpsDB 内のページリンクにはドメインを書かず `/` 始まりの相対パス（例：`[検索構文](/wiki/search_syntax)`）または独自短縮記法（`w<id>`, `u<id>`, `l<id>`, `r<id>`, `[[slug]]`, `@user`, `{{query}}`, `t<thread>.<num>`）を使う。
  - vpsDB の Markdown 仕様（`frontend/src/lib/markdown.ts`：画像は自動除去、1 回の改行がそのまま改行になる等）と矛盾しない記述にし、そのまま Wiki エディタへ貼り付けられるコードブロック形式で提示する。

## コミット・PR 規約

- Conventional Commits は採用していない。
- コミットメッセージは変更内容と理由が分かりやすい日本語で簡潔に書く（ユーザーから指定があれば英語）。
- エージェントが git コミットを作成する場合は、使用モデルに関わらず末尾に `Co-Authored-By: Antigravity <noreply@google.com>` を統一して含める。
- 特定の Issue に紐づく PR を作成する場合は、本文に `close #<番号>` を含める。

## 編集禁止・境界

- `.env`、`cookies.txt`、`media/` などのローカル環境設定・ユーザーデータは勝手に編集・削除しない（ただし、Cloudflare Quick Tunnel の起動・停止に伴う `.env` の `*.trycloudflare.com` 追加・削除は例外として自動で行う）。
- 生成物（`frontend/src/lib/schema.ts`、`frontend/src/lib/paraglide/`、`frontend/static/mockServiceWorker.js` など）を手動で直接編集しない。
