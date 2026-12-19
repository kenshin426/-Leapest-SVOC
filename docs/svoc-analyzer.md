# SVOC解析テスト版

この変更は既存のLeapestの単語学習機能を維持したまま、メニューから開く構文解析ページを追加します。

## 機能
- 英文の直接入力、PNG/JPEG/WebP画像、PDF（最大8MB）
- 主節・従属節のSVOCMと文型を色分け
- 日本語訳、文法解説、不確実性の注意事項
- 解析履歴は保存しません

## Vercelでの設定
1. このフォークを独立したVercelプロジェクトとしてインポート。
2. Environment Variablesに `GEMINI_API_KEY` を追加（ブラウザ側には設定しない）。
3. 必要に応じて `GEMINI_MODEL` を設定（デフォルト `gemini-2.5-flash`）。
4. `npm install`、`npm run lint`、`npm run build` で確認してデプロイ。

`/api/svoc` はVercel Serverless Functionです。Vite開発サーバー単体（`npm run dev`）ではAPIが存在しないため、API込みのローカル動作にはVercel CLIを利用してください。

## 注意
- PDFはGeminiに直接送信します。長大なPDFは対象外です。解析対象は先頭10文です。
- OCRや解析の正確性を保証するものではありません。英文を確認して使用してください。
- テスト版のため認証・IPレート制限・費用上限を実装していません。**公開運用前に認証、レート制限、APIの利用上限、PDFのページ数制限**を実装してください。
- Leapest既存のFirebase設定を引き継ぐ場合、元アプリのデータに接続する可能性があります。公開前にテスト専用Firebaseプロジェクトに切り替えてください。
