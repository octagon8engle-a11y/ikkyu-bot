import calendar
import os
from datetime import datetime, timezone, timedelta

JST = timezone(timedelta(hours=9))
WINDOW_HOURS = 3
MONTHLY_FREE_LIMIT = int(os.getenv("LINE_MONTHLY_FREE_LIMIT", "200"))


def get_current_3h_window_start(now: datetime = None) -> str:
    """現在時刻（JST）が属する3時間枠の開始時刻（YYYY-MM-DD HH:00:00）を返す"""
    current = now.astimezone(JST) if now else datetime.now(JST)
    start_hour = (current.hour // WINDOW_HOURS) * WINDOW_HOURS
    window_start = current.replace(hour=start_hour, minute=0, second=0, microsecond=0)
    return window_start.strftime("%Y-%m-%d %H:%M:%S")


def calculate_gate_status(supabase_client) -> dict:
    """
    今月の残り通数と残り日数から「本日の無料枠上限（daily_limit）」を自動計算し、
    本日のログ件数が上限未満なら閑散期(idle)、上限以上なら繁忙期(busy)と判定する。
    ※エラー応答もLINE通数に含まれる前提で、chat_logs_v2_1 の全件をカウント。
    """
    now = datetime.now(JST)
    window_start = get_current_3h_window_start(now)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0).strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    last_day = calendar.monthrange(now.year, now.month)[1]
    days_left = last_day - now.day + 1  # 今日を含む今月の残り日数

    try:
        # 1. 今月の累計ログ件数（エラー込み）
        res_month = (
            supabase_client.table("chat_logs_v2_1")
            .select("id", count="exact")
            .gte("created_at", month_start)
            .execute()
        )
        used_this_month = (
            res_month.count if res_month.count is not None else len(res_month.data)
        )

        # 2. 本日の累計ログ件数（エラー込み）
        res_today = (
            supabase_client.table("chat_logs_v2_1")
            .select("id", count="exact")
            .gte("created_at", today_start)
            .execute()
        )
        used_today = (
            res_today.count if res_today.count is not None else len(res_today.data)
        )

        # 3. 3時間枠の件数（参考値・既存互換用）
        res_slot = (
            supabase_client.table("chat_logs_v2_1")
            .select("id", count="exact")
            .gte("created_at", window_start)
            .execute()
        )
        slot_log_count = (
            res_slot.count if res_slot.count is not None else len(res_slot.data)
        )

        # 4. 本日の課金問答数（LP表示用）
        res_paid_today = (
            supabase_client.table("chat_logs_v2_1")
            .select("id", count="exact")
            .gte("created_at", today_start)
            .eq("billing_type", "paid")
            .execute()
        )
        today_paid_count = (
            res_paid_today.count
            if res_paid_today.count is not None
            else len(res_paid_today.data)
        )

        # 5. 月間残り通数と、本日の無料上限（暴走防止キャップ）を自動計算
        remaining_month = max(0, MONTHLY_FREE_LIMIT - used_this_month)
        if remaining_month <= 0:
            daily_limit = 0
            today_remaining = 0
        else:
            daily_limit = max(1, remaining_month // days_left)
            today_remaining = max(0, daily_limit - used_today)

        is_busy = today_remaining <= 0
        traffic_state = "busy" if is_busy else "idle"

        return {
            "traffic_state": traffic_state,
            "is_busy": is_busy,
            "slot_log_count": slot_log_count,
            "window_start": window_start,
            "today_paid_count": today_paid_count,
            "is_open": not is_busy,
            # LP表示・自動管理用の追加フィールド
            "monthly_free_limit": MONTHLY_FREE_LIMIT,
            "used_this_month": used_this_month,
            "remaining_month": remaining_month,
            "days_left": days_left,
            "used_today": used_today,
            "daily_limit": daily_limit,
            "today_remaining": today_remaining,
        }
    except Exception as e:
        print(f"Gate status calculation error: {e}")
        return {
            "traffic_state": "idle",
            "is_busy": False,
            "slot_log_count": 0,
            "window_start": window_start,
            "today_paid_count": 0,
            "is_open": True,
            "monthly_free_limit": MONTHLY_FREE_LIMIT,
            "used_this_month": 0,
            "remaining_month": MONTHLY_FREE_LIMIT,
            "days_left": days_left,
            "used_today": 0,
            "daily_limit": max(1, MONTHLY_FREE_LIMIT // max(1, days_left)),
            "today_remaining": max(1, MONTHLY_FREE_LIMIT // max(1, days_left)),
        }


def evaluate_user_access(is_busy: bool, remaining_count: int) -> str:
    """
    閑散期・繁忙期と残りチケット数から動きを決める
    - 閑散期(idle): チケットを消費せず無料問答（billing_type = 'free'）
    - 繁忙期(busy) かつ 残数あり: チケットを1消費して問答（billing_type = 'paid'）
    - 繁忙期(busy) かつ 残数0: 一休さんの気まぐれお断り＆お布施案内
    """
    if not is_busy:
        return "allow_free"
    if remaining_count > 0:
        return "allow_paid"
    return "blocked_busy"
