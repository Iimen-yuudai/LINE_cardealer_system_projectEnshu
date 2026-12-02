公式LINE セットアップ手順
ファイル
ファイル	役割
richmenu_2500x1686.png	リッチメニュー画像(仮。デザインデータから2500x1686で書き出し直す)
richmenu.json	6分割のタップ領域とボタンの動作
setup_richmenu.py	メニューの作成・画像アップロード・既定設定
app.py	Webhookサーバー(友だち追加あいさつ + AI相談)
手順
LINE公式アカウントを作成: LINE Official Account Manager (https://manager.line.biz/)
Messaging APIを有効化: 同じManagerの[設定]>[Messaging API]。プロバイダーを選ぶとチャネルが作られる
LINE Developersコンソールで次を控える
[チャネル基本設定] チャネルシークレット
[Messaging API設定] チャネルアクセストークン(発行)
Official Account Managerの[応答設定]
あいさつメッセージ: オフ(app.pyが送るため)
応答メッセージ: オフ
Webhook: オン
richmenu.json の REPLACE_ME を実際のURLに置換
サーバーを公開(HTTPSが必須)し、Developersコンソールの[Webhook URL]に https://<ドメイン>/callback を設定して[検証]
ローカル確認: python app.py + ngrok http 8000
本番: Cloud Run / Render など。起動コマンド gunicorn app:app
リッチメニュー登録
(.env に LINE_CHANNEL_ACCESS_TOKEN を設定済みであること)
python setup_richmenu.py --clean
同じ画面のQRコードで友だち追加して動作確認
Gemini API について
APIキーは Google AI Studio (https://aistudio.google.com/apikey) で発行し、.env の GEMINI_API_KEY に設定
既定モデルは gemini-3.5-flash-lite(無料枠あり・高速)。回答の質を上げたい場合は .env で GEMINI_MODEL=gemini-3.8-flash に変更
会話は store=False で送信し、履歴はサーバー側のメモリで管理
無料枠では、送った内容がGoogleのサービス改善に使われます。 お客様の実際のやり取りを扱う本番運用は、有料枠への切り替えを検討してください(コードの変更は不要で、課金設定のみ)
