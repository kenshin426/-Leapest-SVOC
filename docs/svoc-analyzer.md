# SVOC解析テスト版（無料・オープンソース構文解析）

## 構成
- React画面：英文・画像・PDFの入力と解析結果表示
- Vercel API：ファイルを無料解析サーバーへ中継
- parser-service：spaCy依存構造解析 + benepar句構造解析 + Tesseract OCR + PyMuPDF

有料LLM APIは呼び出しません。ChatGPTの利用枠も消費しません。

## 無料解析サーバーの起動
Dockerが利用できる環境で:
```bash
cd parser-service
docker build -t leapest-svoc .
docker run -p 7860:7860 leapest-svoc
```

## 公開
1. Hugging Face SpacesでDocker SDKのSpaceを作成し、`parser-service/` の内容をアップロード。
2. Spaceが起動したら `https://<space-name>.hf.space` のようなURLを確認。
3. Vercelプロジェクトの環境変数 `SVOC_PARSER_URL` にそのURLを登録。
4. 再デプロイ。

無料CPU環境はスリープ・起動待ち・メモリ制限があり、常時高速動作を保証しません。利用前に各サービスの最新の無料枠を確認してください。

## 精度について
spaCyとbeneparは一般的な英語の統語解析モデルです。学校文法のSVOCと依存文法の関係は一対一ではありません。現在のS/V/O/C/M割当は暫定ルールであり、大学入試英文で正確性が保証されるものではありません。翻訳や自然言語の文法解説も現状は生成しません。構文木・依存ラベルを根拠として表示し、誤りを評価するテストセットで規則を改善してください。

## 対応ファイル
- PNG/JPEG/WebP画像（Tesseract英語OCR）
- PDF（テキスト抽出、画像PDFはOCR）
- 最大8MB、PDF先頭10ページ、解析先頭10文

## 公開前の必須事項
認証、レート制限、アップロードのページ数制限、CORSの許可元制限、テスト用Firebase分離を行ってください。無料ホスティングでも通信・CPU・ストレージの制限があります。
