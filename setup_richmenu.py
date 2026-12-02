"""リッチメニューを作成して、全ユーザーの既定メニューに設定する。

使い方:
  .env に LINE_CHANNEL_ACCESS_TOKEN を設定しておく
  python setup_richmenu.py                 # richmenu.json + richmenu_2500x1686.png
  python setup_richmenu.py --clean         # 既存のリッチメニューを全削除してから作成
  python setup_richmenu.py my.json my.png  # ファイルを指定
"""
import json
import os
import sys

import requests
from dotenv import load_dotenv

load_dotenv()  # .env を読み込む
TOKEN = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN")
if not TOKEN:
    sys.exit("環境変数 LINE_CHANNEL_ACCESS_TOKEN を設定してください")

HEADERS = {"Authorization": f"Bearer {TOKEN}"}
API = "https://api.line.me/v2/bot"
API_DATA = "https://api-data.line.me/v2/bot"

args = [a for a in sys.argv[1:] if not a.startswith("--")]
clean = "--clean" in sys.argv
json_path = args[0] if len(args) > 0 else "richmenu.json"
image_path = args[1] if len(args) > 1 else "richmenu_2500x1686.png"


def check(res, step):
    if not res.ok:
        sys.exit(f"[失敗] {step}: {res.status_code} {res.text}")
    print(f"[OK] {step}")
    return res


with open(json_path, encoding="utf-8") as f:
    menu = json.load(f)

if "REPLACE_ME" in json.dumps(menu):
    print("[警告] richmenu.json に REPLACE_ME のURLが残っています(テスト用なら続行できます)")

size_mb = os.path.getsize(image_path) / 1024 / 1024
if size_mb > 1:
    sys.exit(f"画像が {size_mb:.2f}MB です。Messaging API経由の上限は1MBです")

if clean:
    res = check(requests.get(f"{API}/richmenu/list", headers=HEADERS), "既存メニューの取得")
    for m in res.json().get("richmenus", []):
        check(requests.delete(f"{API}/richmenu/{m['richMenuId']}", headers=HEADERS),
              f"削除 {m['name']}")

check(requests.post(f"{API}/richmenu/validate", headers=HEADERS, json=menu), "定義の検証")

res = check(requests.post(f"{API}/richmenu", headers=HEADERS, json=menu), "リッチメニュー作成")
rich_menu_id = res.json()["richMenuId"]
print("richMenuId:", rich_menu_id)

content_type = "image/png" if image_path.lower().endswith(".png") else "image/jpeg"
with open(image_path, "rb") as img:
    check(requests.post(f"{API_DATA}/richmenu/{rich_menu_id}/content",
                        headers={**HEADERS, "Content-Type": content_type}, data=img),
          "画像アップロード")

check(requests.post(f"{API}/user/all/richmenu/{rich_menu_id}", headers=HEADERS),
      "既定メニューに設定")
print("完了。LINEアプリでトークを開き直すとメニューが表示されます。")
