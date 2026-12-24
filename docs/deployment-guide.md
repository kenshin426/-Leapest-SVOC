# Leapest-SVOC: テスト用Webサイト公開手順

これはデプロイ準備手順です。**GitHubへのコミットだけでは公開されません**。
元の Leapest 本体を変更せず、別のVercelプロジェクトを作ります。

## 1. 解析サーバーを Hugging Face Docker Space に配置

> **2026年12月時点の注意**：Hugging Face公式ドキュメントでは、Docker/Gradioなど計算処理付きSpaceの新規作成に有料プランが必要と説明されています。CPU Basicの実行単価が0でも、新規Space作成が無料とは限りません。無料が絶対条件の場合、ここで有料プランに登録しないでください。 https://huggingface.co/docs/hub/spaces-overview
>
> まずWeb画面をVercelの無料枠でプレビュー公開し、解析サーバーはローカルDockerで検証するのが料金面で安全です。ローカルDockerをWebから接続するには公開トンネル等が別途必要です。公開トンネルを無防備に開かないでください。

1. Hugging Face にログインし、**New Space** を選択（有料プランが利用できる場合のみ）。
2. Space名を例として `leapest-svoc-parser` に設定。SDK は **Docker** を選択。
3. Docker Spaceを作れる契約か確認。**無料利用に限定する場合、課金を伴う操作は行わない**。
4. このリポジトリの `feat/svoc-analyzer` ブランチから `parser-service/` 内のファイルを Space リポジトリの**ルート**へ配置。
5. `SPACE_README.md` を Space リポジトリの **README.md** という名前で配置（Docker SDK / port 7860 の設定）。
6. Buildが成功し Space が Running になったら `https://<Spaceのサブドメイン>.hf.space/health` にアクセスし、JSON応答を確認。

**注意**: Hugging Face Space のルートに `parser-service/` ディレクトリだけを置いても Dockerfile は認識されません。Dockerfile と main.py などをルートに置いてください。大量の機械学習モデルのダウンロードには時間・ディスク容量が必要です。Free CPU枠での動作は未検証です。

## 2. Vercelにフロントエンドを公開（単独で先に可能）

1. Vercelにログインして **Add New → Project** を開き、GitHubの `kenshin426/-Leapest-SVOC` をImport。
2. 元のLeapestとは**別のVercelプロジェクト名**（例：`leapest-svoc-preview`）を指定。
3. Root Directory はリポジトリ直下。Framework Preset は Vite。Build Command は `npm run build`、Output Directory は `dist`。
4. Production Branch を `feat/svoc-analyzer` に設定（または本ブランチのPreview Deploymentを利用）。間違えて `main` のみを公開するとSVOC機能は出ません。
5. Vercelのプロジェクト設定の Environment Variables に **`SVOC_PARSER_URL`** = 手順1で確認した Space URL（末尾 / なし）を設定。Production/Preview の対象環境も確認。
6. Deploy / Redeploy。生成されたVercel URLのSVOC画面を開いて英文を入力する。次に画像/PDFの抽出を試す。

Vercel上で `/api/svoc` と `/api/svoc-extract` が動くため、ブラウザからHugging Faceのサーバーへ直接アクセスする必要はありません。

## 3. 動作確認

- Space: `GET /health` が `{"ok":true,...}` を返す。
- ブラウザ: `He runs fast.` と `She is a doctor.` を入力して解析できる。
- テキストPDF: 「画像・PDFから英文を抽出」→入力欄の英文を修正→SVOC解析。
- 画像: OCR信頼度警告が出た場合は原本と照合。
- `SVOC_PARSER_URLが未設定` と出た場合はVercel環境変数と再デプロイを確認。
- 502/タイムアウトはSpaceの休止・ビルド失敗・メモリ不足などを確認。

## 4. 公開前の注意

- 初期構成は公開APIに認証・レート制限がありません。**一般公開を推奨する状態ではありません**。個人用の短時間テストで確認し、公開前に認証や制限を追加してください。
- サーバー側でファイルサイズ上限を設定していますが、OCR実行時間・ページ数・ユーザー数の上限が十分とは限りません。
- spaCyによる推定SVOCは誤る可能性があります。評価コードは作りましたが実際の正答率はまだ未測定です。
- クラウド利用規約と無料枠を必ず確認してください。無料枠の条件は変更されることがあります。
- 元のLeapestのFirebase設定を流用する場合は、誤って既存ユーザーのデータを変更しないようテスト用プロジェクトへ分離することを推奨します。

## 公式参考

- Hugging Face Docker Spaces: https://huggingface.co/docs/hub/spaces-sdks-docker
- Vercel Git deployments: https://vercel.com/docs/git
- Vercel environment variables: https://vercel.com/docs/environment-variables
