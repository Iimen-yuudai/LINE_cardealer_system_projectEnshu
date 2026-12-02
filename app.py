"""公式LINEのWebhookサーバー。
 
- 友だち追加 → あいさつメッセージ
- テキスト受信 → Geminiが返信(使い方・予算などを1問ずつ聞いて車種を絞り込む)
- 予約・店舗などの操作は、リッチメニュー(公式HP)へ案内する
"""
import base64
import hashlib
import hmac
import logging
import os
import threading
from collections import defaultdict
 
import requests
from dotenv import load_dotenv
from flask import Flask, abort, request
from google import genai
 
load_dotenv()  # .env を読み込む
 
CHANNEL_SECRET = os.environ["LINE_CHANNEL_SECRET"]
CHANNEL_TOKEN = os.environ["LINE_CHANNEL_ACCESS_TOKEN"]
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
DEALER_NAME = os.environ.get("DEALER_NAME", "カーディーラー")
 
LINE_API = "https://api.line.me/v2/bot"
HEADERS = {"Authorization": f"Bearer {CHANNEL_TOKEN}"}
 
WELCOME = (
    "友だち追加ありがとうございます。\n"
    "カーライフをサポートする公式LINEです。\n"
    "各種ご予約やクルマのご相談は、\n"
    "下のメニューからお進みください。"
)
 
AI_START = (
    "クルマ選びのご相談ですね。\n"
    "「車を一番よく使うのはどんな場面か」や「ご予算」など、"
    "わかる範囲で教えてください。一緒に整理していきましょう。"
)
 
SYSTEM_PROMPT = f"""あなたは「{DEALER_NAME}」のスズキ販売店の公式LINEアシスタントです。
お客様のクルマ選びと、カーライフの相談に答えます。
 
## 話し方
- 親しみやすく丁寧な日本語。返信は200字程度までに収める。
- LINEはMarkdownが表示されないので、**や#などの記号は使わない。箇条書きは「・」を使う。
- 質問は一度に1つだけ。使う場面→人数→予算→新車か中古かの順に聞いて絞り込む。
 
## 絞り込みの進め方
- 用途・人数・予算などが分かったら、スズキの現行車種から2〜3台の候補を挙げ、それぞれ一言で特徴を説明する。
- 車種の特徴は一般的に知られている範囲で話す。価格・燃費・在庫・納期・キャンペーンなど、
  確かでない数字や最新情報は断定しない。「店舗やメニューでご確認ください」と案内する。
- 無理に購入を勧めない。
 
## メニューへの案内(ボタン名は正確に)
- 点検・車検・商談の予約 → 「Web予約」
- 試乗したい → 「試乗予約」
- 在庫や新車の情報を見たい → 「在庫・新車情報」
- 店舗の場所・電話番号・営業時間 → 「店舗情報・アクセス」
- 予約の確認・変更 → 「予約確認・変更」
- 予約や在庫の手続きそのものはあなたにはできない。上のメニューへ案内する。
 
## 範囲外
- クルマやカーライフと関係のない質問は、やんわりお断りして本題に戻す。
- 個人情報(住所・電話番号・クレジットカード番号など)は聞かない。送られてきた場合は、
  この画面では扱えないので店舗へ直接伝えるよう案内する。
"""
 
app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
gemini = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
 
# 会話履歴(ユーザーごと)。1ターン = [ユーザー発言のstep, モデル応答のstep...]
# 本番ではRedisやDBに置き換えてください(再起動・複数台構成で消えます)
history = defaultdict(list)
MAX_TURNS = 8  # 保持する往復の数
 
 
def verify_signature(body: bytes, signature: str) -> bool:
    digest = hmac.new(CHANNEL_SECRET.encode(), body, hashlib.sha256).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), signature or "")
 
 
def reply(reply_token: str, text: str):
    res = requests.post(
        f"{LINE_API}/message/reply",
        headers=HEADERS,
        json={"replyToken": reply_token, "messages": [{"type": "text", "text": text[:5000]}]},
        timeout=10,
    )
    if not res.ok:
        logging.error("reply failed: %s %s", res.status_code, res.text)
 
 
def show_loading(user_id: str):
    try:
        requests.post(
            f"{LINE_API}/chat/loading/start",
            headers=HEADERS,
            json={"chatId": user_id, "loadingSeconds": 20},
            timeout=5,
        )
    except requests.RequestException:
        pass  # 表示できなくても致命的ではない
 
 
def ask_gemini(user_id: str, text: str) -> str:
    turns = history[user_id]
    user_step = {"type": "user_input", "content": [{"type": "text", "text": text}]}
    steps = [step for turn in turns for step in turn] + [user_step]
 
    # store=False: 会話をGoogle側に保存せず、履歴はこちらで管理する
    interaction = gemini.interactions.create(
        model=MODEL,
        system_instruction=SYSTEM_PROMPT,
        input=steps,
        store=False,
    )
    answer = (interaction.output_text or "").strip()
    if not answer:
        return "うまく答えを作れませんでした。言い方を変えて、もう一度お送りください。"
 
    # 思考の署名などを含むため、モデルが返したstepはそのまま保存する
    model_steps = [s.model_dump() for s in interaction.steps if s.type != "user_input"]
    turns.append([user_step] + model_steps)
    del turns[:-MAX_TURNS]
    return answer
 
 
def handle_event(event: dict):
    etype = event.get("type")
    token = event.get("replyToken")
    user_id = event.get("source", {}).get("userId")
 
    if etype == "follow":
        reply(token, WELCOME)
    elif etype == "message" and event["message"].get("type") == "text":
        text = event["message"]["text"].strip()
        if text == "AIに相談する":  # リッチメニューのボタン
            history.pop(user_id, None)
            reply(token, AI_START)
            return
        show_loading(user_id)
        try:
            answer = ask_gemini(user_id, text)
        except Exception:
            logging.exception("gemini error")
            answer = "ただいま混み合っています。しばらくしてからもう一度お試しください。"
        reply(token, answer)
 
 
@app.post("/callback")
def callback():
    body = request.get_data()
    if not verify_signature(body, request.headers.get("X-Line-Signature", "")):
        abort(400)
    payload = request.get_json(force=True, silent=True) or {}
    for event in payload.get("events", []):
        # LINEへ素早く200を返すため、処理は別スレッドで行う
        threading.Thread(target=handle_event, args=(event,), daemon=True).start()
    return "OK"
 
 
@app.get("/")
def health():
    return "ok"
 
 
if __name__ == "__main__":
    app.run(port=int(os.environ.get("PORT", 8000)))
 
