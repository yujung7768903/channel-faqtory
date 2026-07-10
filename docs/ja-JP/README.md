**言語:** [한국어](../../README.md) | [English](../en-US/README.md) | 日本語 | [简体中文](../zh-CN/README.md) | [ภาษาไทย](../th-TH/README.md)

# channel-faqtory

FAQ関連のURLひとつから、チャネルトーク(Channel Talk)のFAQ一括登録用Excelファイルを自動生成する、Claude Code / Codex両対応プラグインです。

## 機能の概要

| スキル | 何を作るか |
|---|---|
| `faqtory` | FAQページのURL → チャネルトークFAQ一括登録用Excel |
| `faqtory-audio` | 顧客対応通話の録音zip → チャネルトークFAQ一括登録用Excel |
| `faqtory-docs` | 対応マニュアルの画像/PDF(フォルダまたはzip) → チャネルトークFAQ一括登録用Excel |
| `channel-campaign` | 自然言語のリクエスト → チャネルトークのマーケティングキャンペーン設定案(Markdown) |
| `channel-workflow` | 自然言語のシナリオ → チャネルトークの対応自動化ワークフロー設定案(Markdown) |
| `channel-develop` | チャネルトークウィジェットの導入・連携自動化 + Open API連携コードの作成 |

## インストール

### 必要環境

```bash
python3 -m pip install -r src/requirements.txt
python3 -m playwright install chromium
```

`channel-develop`専用:

```bash
node -v
```

なければOSに合わせてインストールしてください:

| OS | インストールコマンド |
|---|---|
| macOS (Homebrew) | `brew install node` |
| Windows (winget) | `winget install OpenJS.NodeJS.LTS` |
| Linux (Debian/Ubuntu, apt) | `sudo apt install nodejs npm` |
| その他 | [nodejs.org](https://nodejs.org)からインストーラーをダウンロード |

### マーケットプレイスからインストール

**Claude Code**

```shell
/plugin marketplace add yujung7768903/channel-faqtory
/plugin install channel-faqtory@channel-faqtory
```

アップデート:
```shell
claude plugin marketplace update
```

アンインストール:
```shell
/plugin uninstall channel-faqtory@channel-faqtory
```

**Codex**

```shell
codex plugin marketplace add https://github.com/yujung7768903/channel-faqtory --ref main
codex plugin add channel-faqtory@channel-faqtory
```

アップデート:
```shell
codex plugin marketplace upgrade channel-faqtory
```

削除:
```shell
codex plugin remove channel-faqtory@channel-faqtory
```

> GitHubのmainに新しいコミットが上がっても自動では更新されません — マーケットプレイスはpull方式のため、最新版を取得するには上記のアップデートコマンドを直接実行してください。

### コードを直接ダウンロードしてローカルで実行

```shell
git clone https://github.com/yujung7768903/channel-faqtory.git
cd channel-faqtory
python3 -m pip install -r src/requirements.txt
python3 -m playwright install chromium
```

```shell
# Claude Code
/plugin marketplace add /path/to/channel-faqtory
/plugin install channel-faqtory@channel-faqtory

# Codex
codex plugin marketplace add /path/to/channel-faqtory
codex plugin add channel-faqtory@channel-faqtory
```

インストール後は、追加のパス設定なしで以下のようにリクエストするだけです。

## 使い方

### FAQ Excelの生成 (`faqtory`)

プラグインをインストール後、FAQページのURLひとつからチャネルトークFAQ一括登録用Excelを生成します。Codexも同じ`src/skills/faqtory`スキルを参照します。

| ケース | リクエスト例 |
|---|---|
| Claude Codeのスラッシュコマンド | `/faqtory <url>` |
| 自然言語のリクエスト(Claude Code / Codex共通) | 「このURLでチャネルトークFAQのExcelを作って: `<url>`」 |

### 通話録音からのFAQ抽出 (`faqtory-audio`)

顧客対応の通話録音をまとめたzipファイルからもFAQ Excelを作成できます。文字起こしはローカルで行われるため、API利用料や回数制限はありません。

| ケース | リクエスト例 |
|---|---|
| デフォルト(目標時間を指定しない — 処理開始前に一度確認、デフォルト30分) | 「このzipファイルでチャネルトークFAQのExcelを作って: `<zipのパス>`」 |
| 目標処理時間を事前に指定(10分/20分/30分) | 「このzipでFAQのExcelを作って、10分以内に: `<zipのパス>`」 |

目標時間を超える通話は処理されずスキップされるため、すべて処理したい場合はより長い時間を指定して再度依頼してください。処理時間は通話の長さとCPU性能に比例します(より精度の高いモデルに変更したい場合は`--model-size medium`などで上書きしてください)。

### マニュアル文書からのFAQ抽出 (`faqtory-docs`)

顧客対応マニュアルを撮影・スキャンした画像やPDF(フォルダまたはzipのパス)からもFAQ Excelを作成できます。OCRは使わず、Readツールで画像/PDFを直接視覚的に読み取って抽出します。

| ケース | リクエスト例 |
|---|---|
| デフォルトのリクエスト | 「このフォルダでチャネルトークFAQのExcelを作って: `<フォルダまたはzipのパス>`」 |

抽出を開始する前に、「読み取った内容をテキストファイルとして残し、各FAQの参照元文書を記録するか」を一度確認されます(デフォルト: いいえ、そのまま進める)。

### キャンペーン設定案の生成 (`channel-campaign`)

自然言語のリクエスト一文から、チャネルトークのマーケティングキャンペーン設定案を作成します。実際のキャンペーンは作成・配信されず、チャネルトークのエディタにそのまま貼り付けられるMarkdown設定案文書(`output/campaign-plan/`)までを作成します。

| ケース | リクエスト例 |
|---|---|
| 再来訪キャンペーン | 「直近30日で3回以上来訪したが購入していない顧客向けに再来訪キャンペーンを作って」 |

チャネルトークのキャンペーンにはFAQ Excelのような公式の一括インポート形式がないため、このスキルは文書生成までを行い、実際のキャンペーン作成・配信は担当者がチャネルトークのエディタで直接行います。

### ワークフロー設計案の生成 (`channel-workflow`)

自然言語のシナリオリクエスト一文から、チャネルトークのワークフロー(対応自動化: トリガー・フィルタリング・段階的アクション・分岐)設定案を作成します。アウトバウンドのマーケティングキャンペーン専用の`channel-campaign`とは異なり、このスキルはインバウンドの対応ボット・自動化シナリオ専用です。実際のワークフローは作成されず、Markdown設定案文書(`output/workflow-plan/`)までを作成します。

| ケース | リクエスト例 |
|---|---|
| 基本のシナリオリクエスト | 「病院の診療予約と相談管理をして」 |
| 参考にするホームページURLも併せて提示 | 「〇〇動物病院の相談自動化を作って、https://oo-vet.com を参考にして」 |

電話(IVR)トリガーやモジュール型ワークフローは対象外です。

### チャネルトーク導入自動化 & Open API開発支援 (`channel-develop`)

チャネルトークが公式に提供する導入用MCPサーバー(`channel-talk-integration`)を使い、ウィジェット導入・イベント連携・会員情報連携を代行する(A)か、チャネルトークのOpen API(`https://api.channel.io`、ドキュメント: [api-doc.channel.works](https://api-doc.channel.works))を使った連携コードを作成します(B)。FAQ Excel生成とは異なり、プロジェクトのコードを直接変更します。

| ケース | リクエスト例 |
|---|---|
| A. ウィジェット導入 | 「チャネルトークを導入して」 |
| A. イベント連携 | 「イベント連携して」 |
| A. 会員情報連携 | 「会員情報連携して」 |
| B. Open API連携コードの作成 | 「ユーザーチャット一覧を取得するコードを書いて」 |
| B. Open API連携コードの作成 | 「Webhook登録用のスクリプトを作って」 |

MCPサーバーはリポジトリの`src/.mcp.json`(プラグインルート基準では`.mcp.json`)にバンドルされているため、プラグインをインストール・有効化すると自動的に起動し、初回のみMCPサーバー接続の承認が必要です。B作業のコードは、該当のOpenAPI仕様に沿って認証(`x-access-key`/`x-access-secret`)・バージョンヘッダー(`Channel-Version`)・レート制限を反映して作成されます。

## さらに詳しく

内部の動作方式(クローリング/サブエージェント並列処理/質問生成ルール)、マーケットプレイスへの公開手順、既知の制限事項は[`docs/DEVELOPMENT.md`](../DEVELOPMENT.md)(韓国語のみ)にまとめられています。
