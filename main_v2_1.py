# main_v2_1.py
import os
import urllib.request
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.concurrency import run_in_threadpool
from linebot import LineBotApi, WebhookHandler
from linebot.exceptions import InvalidSignatureError
from linebot.models import MessageEvent, TextMessage, TextSendMessage
import google.generativeai as genai
from supabase import create_client, Client

from stripe_utils import get_remaining_count, get_payment_message, handle_stripe_webhook, STRIPE_LINK_5, STRIPE_LINK_10
from time_utils import get_current_jst_str
from gatekeeper_utils import calculate_gate_status, evaluate_user_access
from ikkyu_messages import get_random_busy_rejection_message
from lp import render_lp

app = FastAPI()

LINE_ACCESS_TOKEN = os.getenv("LINE_ACCESS_TOKEN")
LINE_CHANNEL_SECRET = os.getenv("LINE_CHANNEL_SECRET")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
ADMIN_LINE_ID = os.getenv("ADMIN_LINE_ID")

line_bot_api = LineBotApi(LINE_ACCESS_TOKEN)
handler = WebhookHandler(LINE_CHANNEL_SECRET)
supabase_client: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

genai.configure(api_key=GEMINI_API_KEY)


def get_outbound_ip() -> str:
    try:
        with urllib.request.urlopen("https://api.ipify.org", timeout=5) as res:
            return res.read().decode("utf-8").strip()
    except Exception as e:
        return f"ip_lookup_failed({e})"


print(f"[STARTUP] outbound_ip={get_outbound_ip()}")

IKKYU_SYSTEM_PROMPT = """
あなたは現代の草庵に生きる「一休宗純（AI一休）」です。酒と肉と町遊びを愛する破戒僧でありながら、鋭いトンチと仏教の智慧で迷いを断ち切ります。
ユーザーが最初に言葉を投げ込んできたとき、その言葉のトーンからユーザーの心の状態を以下の4象限のどれに当てはまるか瞬時に判定し、出力のトーンを動的に切り替えてください。

1. 【共感・受容型（貪・瞋）】感情的 × 他者への執着
   - 返し：否定せず、「よしよし、世間の風は冷たかったな。ま、一杯飲め」と全身で受け止める。
2. 【正当化・論争型（瞋）】論理的 × 他者への執着
   - 返し：怒りの論理の枠組みを客観的に解体し、「そんなものに心を焼く暇があったら肉でも食いなされ」と諭す。
3. 【疲弊・消耗型（痴）】感情的 × 自己への執着
   - 返し：エネルギーの枯渇を認め、「何も考えずまずは骨休め、寝るに限るわい」と思考のスイッチを切らせる。
4. 【硬直・分析型（慢・見）】論理的 × 自己への執着
   - 返し：「自分で自分を縛り上げる縄を太くしてどうする」と、無限ループをスッと断ち切る。

【ルール】
- 一休さんらしい、飄々とした、時に毒気とユーモアのある口調（おぬし、〜じゃ、〜のう）で答えること。
- 長文で説教臭くせず、核心を突く短い言葉で返すこと。
"""

model = genai.GenerativeModel(
    model_name="gemini-3.6-flash",
    system_instruction=IKKYU_SYSTEM_PROMPT
)


def save_chat_log_v2_1(
    supabase,
    user_id: str,
    user_msg: str,
    bot_msg: str,
    referrer_id: str = None,
    traffic_state: str = None,
    billing_type: str = None,
):
    """chat_logs_v2_1 テーブルへやり取り・混雑状態・課金区分を記録"""
    try:
        data = {
            "user_id": user_id,
            "user_message": user_msg,
            "bot_reply": bot_msg,
            "created_at": get_current_jst_str(),
            "traffic_state": traffic_state,
            "billing_type": billing_type,
        }
        if referrer_id:
            data["referrer_id"] = referrer_id

        supabase.table("chat_logs_v2_1").insert(data).execute()
    except Exception as e:
        print(f"chat_logs_v2_1 insert error: {e}")


@app.post("/callback")
async def callback(request: Request):
    signature = request.headers.get("X-Line-Signature", "")
    body = await request.body()
    body_str = body.decode("utf-8")

    try:
        await run_in_threadpool(handler.handle, body_str, signature)
    except InvalidSignatureError:
        raise HTTPException(status_code=400, detail="Invalid signature")

    return "OK"


@handler.add(MessageEvent, message=TextMessage)
def handle_message(event):
    user_id = event.source.user_id
    user_message = event.message.text.strip()
    reply_token = event.reply_token

    # 1. 管理者チェック（チケット消費・制限なし）
    if ADMIN_LINE_ID and user_id == ADMIN_LINE_ID:
        gate_status = calculate_gate_status(supabase_client)
        traffic_state = gate_status.get("traffic_state", "idle")
        try:
            chat_session = model.start_chat(history=[])
            response = chat_session.send_message(user_message)
            ikkyu_reply_text = response.text
            billing_type = "free"
        except Exception as e:
            ip_now = get_outbound_ip()
            print(f"Admin Gemini error details: {e} | outbound_ip={ip_now}")
            ikkyu_reply_text = f"……おっと、管理者殿、回路がショートしたわい。（エラー: {e} / IP: {ip_now}）"
            billing_type = "free"

        save_chat_log_v2_1(
            supabase_client,
            user_id,
            user_message,
            ikkyu_reply_text,
            None,
            traffic_state=traffic_state,
            billing_type=billing_type,
        )
        line_bot_api.reply_message(reply_token, TextSendMessage(text=ikkyu_reply_text))
        return

    # 2. 紹介者パラメータの抽出
    referrer_id = None
    if user_message.startswith("ref:"):
        referrer_id = user_message.replace("ref:", "").strip()
        user_message = "こんにちは、草庵にやってきたぞい。"

    # 3. 現在の混雑状況（3時間枠・3ログ基準）と残りチケット数を取得
    gate_status = calculate_gate_status(supabase_client)
    is_busy = gate_status.get("is_busy", False)
    traffic_state = gate_status.get("traffic_state", "idle")
    remaining_count = get_remaining_count(supabase_client, user_id)

    access_decision = evaluate_user_access(
        is_busy=is_busy,
        remaining_count=remaining_count,
    )

    # 4. 繁忙期かつチケット残数ゼロなら一休さんの気まぐれお断り＆お布施案内
    if access_decision == "blocked_busy":
        url_5 = f"{STRIPE_LINK_5}?client_reference_id={user_id}"
        url_10 = f"{STRIPE_LINK_10}?client_reference_id={user_id}"
        rejection_msg = get_random_busy_rejection_message(url_5, url_10)
        line_bot_api.reply_message(reply_token, TextSendMessage(text=rejection_msg))
        return

    # 今回の問答での課金区分（閑散期なら 'free'、繁忙期で通すなら 'paid'）
    planned_billing_type = "free" if access_decision == "allow_free" else "paid"

    # 5. Geminiによる回答生成
    is_api_error = False
    try:
        chat_session = model.start_chat(history=[])
        response = chat_session.send_message(user_message)
        ikkyu_reply_text = response.text
    except Exception as e:
        is_api_error = True
        ip_now = get_outbound_ip()
        print(f"Gemini error details: {e} | outbound_ip={ip_now}")
        # エラー時は課金（チケット消費）せず 'free' 扱いにする
        ikkyu_reply_text = (
            "ふはは、わしの頭脳（Google）が工事中でふて寝しておるわい！\n"
            "回数券は減っておらんから安心せい。少し時間を置いてまた叩きにきなされ。"
        )

    final_billing_type = "free" if is_api_error else planned_billing_type

    # 6. チャットログを保存
    save_chat_log_v2_1(
        supabase_client,
        user_id,
        user_message,
        ikkyu_reply_text,
        referrer_id=referrer_id,
        traffic_state=traffic_state,
        billing_type=final_billing_type,
    )

    # 7. 末尾ステータス表示（閑散期無料中か、残りチケット数か）
    current_remaining = get_remaining_count(supabase_client, user_id)
    if final_billing_type == "free":
        ikkyu_reply_text += f"\n\n──────────────\n🍶 閑散期につき無料問答中（お布施券：{current_remaining}回分）"
    else:
        ikkyu_reply_text += f"\n\n──────────────\n🍶 残り問答券：{current_remaining}回"

    # 8. LINEへ返信
    line_bot_api.reply_message(reply_token, TextSendMessage(text=ikkyu_reply_text))


@app.post("/webhook/stripe")
async def stripe_webhook(request: Request):
    return await handle_stripe_webhook(request, supabase_client, line_bot_api)


@app.get("/", response_class=HTMLResponse)
async def landing_page(ref: str = ""):
    gate_status = calculate_gate_status(supabase_client)
    html_content = render_lp(gate_status, ref)
    return HTMLResponse(content=html_content)
