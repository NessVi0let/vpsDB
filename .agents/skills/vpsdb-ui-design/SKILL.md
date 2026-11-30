---
name: vpsdb-ui-design
description: >-
  vpsDB (otoDB fork) frontend UI design system, vertical spacing, typography, button sizing,
  theme tokens, and reusable Svelte component catalog. Use whenever creating, modifying,
  or reviewing Svelte components, pages, forms, filters, tables, or CSS in frontend/.
  vpsDBのフロントエンドUIを新規実装・改修・レビューするときは必ずこのスキルを参照すること。
---

# vpsDB UI デザインガイドライン

vpsDB（otoDB フォーク）の既存 UI と違和感のないコンポーネント・画面を実装するための設計ルール。
**コードを書く前に必ずこのガイドを読み、用途の近い既存ファイルを 1〜2 個確認してから実装を始めること。**

---

## 1. デザインの基本方針（フラット＆シャープ・ウィキ型 DB）

- **直角（角丸なし）が基本**:
  - `Section`、`Banner`、`button`、`input`、`select`、`textarea`、`table`、`details`、`WorkCard`、`Pager`、`toast` には `rounded-*` を付けない。
  - **唯一の例外**はタグチップ（`WorkTag.svelte` / `TagFilterInput.svelte` の `rounded-xl border-2`）のみ。それ以外の UI 要素に勝手に角丸やモダンカード風の装飾を入れない。
- **影なし（No box-shadow）が基本**:
  - 階層の表現は **1px の枠線** と **テーマ背景色のコントラスト** で行う（例外はオートコンプリートのドロップダウン `shadow-md` 程度）。
- **カラー・テーマは必ず `otodb` トークンを使う**:
  - 背景: `bg-otodb-bg-primary` / `bg-otodb-bg-faint` / `bg-otodb-bg-fainter`（セクション背景は `bg-otodb-bg-faint/75`）
  - 文字: `text-otodb-content-primary` / `text-otodb-content-faint` / `text-otodb-content-fainter`
  - 枠線: `border-otodb-content-faint` / `border-otodb-content-primary` / `border-otodb-bg-fainter`
  - ハイライト: `otodb-highlight-primary` / `otodb-highlight-secondary`
  - ステータス強調色のみ Tailwind 標準色（`sky-600`, `yellow-600`, `orange-600`, `red-600`, `green-600`）を使用（`Banner.svelte` / `WorkCard.svelte` に統一）。
  - `#fff`、`#000`、`bg-gray-*`、`text-neutral-*` などのハードコード色は禁止（8 種類のライト・ダーク・背景イラスト付きテーマが崩れる）。
- **`frontend/src/app.css` の `@layer base` を尊重する**:
  - `button`、`input[type='submit' | 'button' | 'reset']`、`select`、`label[role='button']` には自動で `border: 1px solid var(--otodb-color-content-faint)` と `background-color: var(--otodb-color-bg-faint)`（および hover / active / disabled）が当たる。
  - `input[type='text' | 'number' | ...]`、`textarea`、`table`（`thead`・ゼブラ行・hover・`th, td`）、`details`、`hr`、`a` にもベーススタイルがある。不要な上書きクラスを重ねない。

---

## 2. フォントサイズとボタンサイズ（最重要：小さくしすぎない）

AI による新規実装では既存 UI より文字やボタンを小さく作りがちなので、以下を厳守する。

### フォントサイズ

- **標準サイズはデフォルト（`text-base` / 16px、サイズクラス指定なし）**。
  - 本文、ラベル、フォーム入力、テーブルセル、**通常のボタン**には `text-sm` や `text-xs` を付けず、デフォルトサイズをそのまま使う。
- **見出しの使い分け**:
  - `<Section>` の見出し（`h1`）: `text-2xl font-bold mb-2`（`Section.svelte` が付与）
  - ソース一覧のタイトルなど強調見出し: `text-lg` + `<strong>`
  - セクション内の小見出し（`h2` / `h3` / `h4` / `h5`）: デフォルトサイズ（`text-base`）または `font-bold`（小さくしない）。
- **`text-sm` / `text-xs` を使ってよい限定箇所**:
  - `text-sm`: `Banner` 内の補足本文、デスクトップ時サイドナビのリンク、`WorkCard` の「+N件」表記。
  - `text-xs`: サイドナビの小見出し、コメントのメタ情報（投稿者・時刻・`#index`）、`WorkTag` 内のクリエイターロール補足、フォーム下の 1 行ヒント文（例: 日付形式の補足）、`work/[work_id]/edit` のような超高密度テーブル領域。
  - **上記以外の通常 UI・操作ボタンに `text-xs` を安易に使わない。**

### ボタンの大きさ（パディング・フォントサイズ）

| 用途 | 推奨スタイル | 既存のお手本 |
| :--- | :--- | :--- |
| フォーム送信・標準ボタン・テーブル内操作 | **クラス指定なし**（ベーススタイル＋16px そのまま）または `px-2` / `px-2 py-1` | `RelationEditor.svelte`, `upload/add/+page.svelte`, `work/+page.svelte` |
| 目立つアクションボタン（承認・却下・モデレーション・ラジオ型選択） | `px-3 py-1`（フォントはデフォルト 16px） | `work/[work_id]/+page.svelte`, `work/[work_id]/edit/+page.svelte` |
| コメント等の操作ボタン | `px-2 py-1`（フォントはデフォルト 16px） | `CommentTree.svelte` |
| ページネーション・もっと読み込む | `p-2`（フォントはデフォルト 16px） | `Pager.svelte`, `LoadMoreButton.svelte` |
| タブ・モード切替ボタン | `padding: 0.2rem 0.5rem`（≒ `px-2 py-0.5`〜`py-1`、16px）＋選択時は `bg-otodb-content-primary text-otodb-bg-primary` | `SourcesViewer.svelte`, `WikiEditor.svelte`, `work/+page.svelte` |
| 密なテーブルセル内のチップ型トグル（ロールやチャプター番号など） | `padding: 0 0.3rem; margin: 0.1rem;`（フォントは親を継承） | `TagEditTable.svelte` |

- **NG パターン**: 普通のアクションボタンに `text-xs px-1.5 py-0.5` や `px-1 py-0 text-xs` を付けて既存ボタンより小さくすること。

---

## 3. オブジェクト同士の縦の余白（最重要：詰まりすぎ・張り付きを防ぐ）

縦方向のリズムは既存の数値に揃える。ブロック間を `mt-0.5` / `gap-0.5` で詰めたり、フォームやテーブルの直後に余白なしでボタン・次ブロックを張り付けたりしない。

| 対象 | 標準の縦余白 | 既存のお手本 |
| :--- | :--- | :--- |
| `<Section>` 同士の間隔 | `mb-4`（`Section.svelte` に内蔵。内側は `px-5 pt-3 pb-6`） | `Section.svelte` |
| `<Section>` 見出し `h1` の下 | `mb-2`（`Section.svelte` に内蔵） | `Section.svelte` |
| 検索フォームと結果エリアの区切り | `<hr class="my-5" />` | `work/+page.svelte`, `tag/+page.svelte` |
| セクション内の別サブブロック区切り | `<hr class="my-2" />` または `<div class="mt-4 border-t pt-3">` | `work/[work_id]/+page.svelte`, `ChapterSegmentEditor.svelte` |
| 設定項目など独立した大きなブロック同士 | `flex flex-col gap-8` | `settings/+page.svelte` |
| 作品カードグリッド / ソース一覧の並び | `gap-x-4 gap-y-4` / `mt-2 flex flex-col gap-y-4` | `work/+page.svelte`, `work/[work_id]/+page.svelte` |
| フォーム内のフィルタ行・入力グループ間 | `mt-2`〜`mt-4`、`gap-y-2`〜`gap-y-4` | `work/+page.svelte`, `tag/+page.svelte` |
| 説明文 → フォーム、テーブル → 送信ボタン | `mt-2`〜`mt-4`（最低 `mt-2` を確保） | `upload/add/+page.svelte` (`mt-4`), `RelationEditor.svelte` (`mt-2`), `tag/+page.svelte` (`mt-2`) |
| サブ見出し・件数表示・コントロール行の下 | `mb-2` | `work/+page.svelte`, `ChapterSegmentEditor.svelte` |
| 通知バナー | `mb-3`（`Banner.svelte` に内蔵） | `Banner.svelte` |
| ページャー / もっと読み込む | `Pager`: `mt-3`、`LoadMoreButton`: `mt-5`（内蔵） | `Pager.svelte`, `LoadMoreButton.svelte` |
| コメント同士 | `my-6`（`margin: 1.5rem 0`） | `CommentTree.svelte` |

### フォームとレイアウトの定石

- **設定・編集フォームは `<table>` の 2 列構成**（`<th><label>...</label></th><td><input ... /></td>`）を基本とする。`app.css` により `:required` が付いた項目の `th > label` には自動で `*` が付く。
- **検索・フィルタのラベル＋入力ペア**は `<div class="flex flex-col">` または `<label class="flex flex-col">` で縦積みし、横並びの複数フィルタは `flex flex-wrap items-start gap-4` で配置する。
- **インライン要素を並べる行**は `flex flex-wrap items-center gap-2`（密な入力ペアのみ `gap-1`）を使う。

---

## 4. 再利用すべき既存コンポーネント（車輪の再発明をしない）

新しい UI を組む前に、まず `frontend/src/lib/` にある既存コンポーネントを使えないか確認する。

- **骨格・通知**: `Section.svelte`（ページ内の各セクション枠・右上タブ `menuLinks`）、`Banner.svelte`（`info` / `warning` / `danger` / `caution`）、`GuidelineWarning.svelte`
- **作品・ソース**: `WorkCard.svelte`、`WorkThumbnail/WorkThumbnail.svelte`、`SourcesViewer.svelte`、`ExternalEmbed/ExternalEmbed.svelte`、`RefreshButton.svelte`
- **タグ**: `WorkTag.svelte`、`WorkTagTree.svelte`、`SongTag.svelte`、`TagsField.svelte`、`TagFilterInput.svelte`、`TagsEditor.svelte`、`TagEditTable.svelte`、`TagSuggestionResults.svelte`
- **関連・チャプター**: `RelationEditor.svelte`、`RelationViewer.svelte`、`ChapterSegmentEditor.svelte`、`TimeRangeInput.svelte`
- **入力・表示補助**: `WorkField.svelte`、`SongField.svelte`、`WikiEditor.svelte`、`WikiView.svelte`、`DisplayText.svelte`、`Time.svelte`、`EditedBy.svelte`、`Connections.svelte`、`CommentTree/CommentTree.svelte`
- **ページング・アイコン**: `Pager.svelte`、`LoadMoreButton.svelte`、`Icon/Icon.svelte`（アイコンは `@iconify-json/gravity-ui` の `icon-[gravity-ui--*]` を使用）
- **フォーム送信・トースト**: `dirtyEnhance` / `dirtyClick`（`$lib/dirty`）、`callSuccessToast` / `callErrorToast` / `callSavingToast` / `callApiErrorToast`（`$lib/toast`）

---

## 5. 用途別のお手本ファイル（実装前に必ず参照）

- **検索＋一覧ページ**: `frontend/src/routes/work/+page.svelte`、`frontend/src/routes/tag/+page.svelte`
- **詳細ページ（左右レイアウト・情報テーブル・タグ・ソース・コメント）**: `frontend/src/routes/work/[work_id]/+page.svelte`、`frontend/src/routes/tag/[tag_slug]/+page.svelte`
- **テーブル型フォーム**: `frontend/src/routes/upload/add/+page.svelte`、`frontend/src/routes/list/new/+page.svelte`、`frontend/src/routes/tag/[tag_slug]/edit/+page.svelte`
- **設定画面（大きめの縦余白）**: `frontend/src/routes/settings/+page.svelte`
- **チェックボックス一括操作テーブル**: `frontend/src/lib/RelationEditor.svelte`、`frontend/src/lib/ChapterSegmentEditor.svelte`

---

## 6. i18n（文言）とセルフレビューチェックリスト

- UI 文言は原則ハードコードせず、`frontend/messages/ja.json` と `frontend/messages/en.json` に Paraglide メッセージキーを追加して `$lib/paraglide/messages.js` 経由で参照する（`ko.json` / `zh-cn.json` の更新は不要。新キー追加後は Paraglide コンパイルが必要）。
- 実装完了前に以下を必ず自己点検する:
  1. **フォントサイズ**: 通常ラベル・入力・ボタンに不要な `text-xs` / `text-sm` が付いていないか？
  2. **ボタンサイズ**: 周辺の既存ボタンと比べて小さすぎたりパディングが不揃いになっていないか？
  3. **縦の余白**: 要素・行・セクション・送信ボタンの間に `mt-2`〜`mt-4` / `gap-y-4` / `my-5` などの適切な縦余白があるか？
  4. **形状と色**: タグチップ以外に `rounded-*` や `shadow-*` を付けていないか？色はすべて `otodb-*` トークン（または定義済みステータス色）か？
  5. **既存再利用**: `Section` / `Banner` / `WorkTag` / `WorkCard` / `Pager` 等の既存コンポーネントを再利用できているか？
