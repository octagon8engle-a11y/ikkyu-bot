from datetime import datetime, timezone, timedelta

JST = timezone(timedelta(hours=9))
WINDOW_HOURS = 3
BUSY_LOG_THRESHOLD = 3  # この枠内のログが3個以上で繁忙期（busy）


def get_current_3h_window_start(now: datetime = None) -> str:
    """現在時刻（JST）が属する3時間枠の開始時刻（YYYY-MM-DD HH:00:00）を返す"""
    current = now.astimezone(JST) if now else datetime.now(JST)
    start_hour = (current.hour // WINDOW_HOURS) * WINDOW_HOURS
    window_start = current.replace(hour=start_hour, minute=0, second=0, microsecond=0)
    return window_start.strftime("%Y-%m-%d %H:%M:%S")


def calculate_gate_status(supabase_client) -> dict:
    """
    現在の3時間枠内のログ件数から閑散期(idle) / 繁忙期(busy)を判定する
    - 枠内ログ3個未満: idle（閑散期・無料問答OK / チケット消費なし）
    - 枠内ログ3個以上: busy（繁忙期・チケット残数ありなら消費して問答 / 残数0ならお断り）
    """
    window_start = get_current_3h_window_start()
    today_prefix = datetime.now(JST).strftime("%Y-%m-%d")

    try:
        res = (
            supabase_client.table("chat_logs_v2_1")
            .select("id", count="exact")
            .gte("created_at", window_start)
            .execute()
        )
        slot_log_count = res.count if res.count is not None else len(res.data)
        is_busy = slot_log_count >= BUSY_LOG_THRESHOLD
        traffic_state = "busy" if is_busy else "idle"

        # LPの繁忙期表示用に「当日の課金問答数（billing_type == 'paid'）」を取得
        res_paid_today = (
            supabase_client.table("chat_logs_v2_1")
            .select("id", count="exact")
            .gte("created_at", f"{today_prefix} 00:00:00")
            .eq("billing_type", "paid")
            .execute()
        )
        today_paid_count = (
            res_paid_today.count
            if res_paid_today.count is not None
            else len(res_paid_today.data)
        )

        return {
            "traffic_state": traffic_state,
            "is_busy": is_busy,
            "slot_log_count": slot_log_count,
            "window_start": window_start,
            "today_paid_count": today_paid_count,
            "is_open": not is_busy,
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
