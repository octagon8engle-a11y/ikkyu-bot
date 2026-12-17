# lp.py
import os
import html


def render_lp(status: dict = None, ref: str = "", **kwargs) -> str:
    status = status or {}
    safe_ref = html.escape(ref.strip()) if ref else ""

    line_url = (
        kwargs.get("line_url")
        or os.getenv("LINE_ADD_FRIEND_URL")
        or os.getenv("LINE_FRIEND_URL")
        or "https://line.me/R/"
    )

    is_busy = bool(
        status.get(
            "is_busy",
            status.get("traffic_state") == "busy" or status.get("is_open") is False,
        )
    )
    today_paid_count = int(status.get("today_paid_count", 0) or 0)
    monthly_free_limit = int(status.get("monthly_free_limit", 200) or 200)
    remaining_month = status.get("remaining_month")
    daily_limit = status.get("daily_limit")
    today_remaining = status.get("today_remaining")

    if remaining_month is not None and daily_limit is not None and today_remaining is not None:
        quota_box_html = f"""
        <div class="quota-box">
            <div class="quota-title">📢 草庵のぶっちゃけ状況（LINE無料枠）</div>
            <div class="quota-row">
                <span>今月の無料枠</span>
                <strong>残り {int(remaining_month)} / {monthly_free_limit} 通</strong>
            </div>
            <div class="quota-row">
                <span>本日の無料枠（暴走防止上限）</span>
                <strong>あと {int(today_remaining)} / {int(daily_limit)} 通</strong>
            </div>
        </div>
        """
    else:
        quota_box_html = ""

    if is_busy:
        live_badge_color = "#e11d48"
        live_status_text = f"本日の無料枠は終了（ファストパス問答：{today_paid_count}回）"
        period_hook = "・本日の無料枠は売り切れ。問答券（ファストパス）で割り込み問答も可能"
        cta_label = "LINEで一休さんと問答する"
        sub_note_text = "無料枠が復活する明日まで待つか、問答券で今すぐ一発ぶつけられます"
    else:
        live_badge_color = "#10b981"
        if today_remaining is not None:
            live_status_text = f"現在空いてます（本日の無料枠：あと{int(today_remaining)}通！）"
        else:
            live_status_text = "現在空いてます（無料問答チャンス！）"
        period_hook = "・今はまだ空いてるゆえ無料チャンス！枠があるうちに好き勝手投げ込まれよ"
        cta_label = "LINEで一休さんと無料問答する"
        sub_note_text = "枠が空いているうちは無料でお試しいただけます（早い者勝ち）"

    live_status_text = html.escape(live_status_text)

    ref_banner_html = ""
    if safe_ref:
        ref_banner_html = f"""
        <div class="ref-notice">
            ✨ 特別なお導き（紹介コード: <span>{safe_ref}</span>）経由で入庵中
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI一休さん｜草庵の門を叩く</title>
    <style>
        :root {{
            --bg: #121214;
            --card: #1e1e24;
            --text: #f3f4f6;
            --muted: #9ca3af;
            --accent: #d97706;
            --accent-light: rgba(217, 119, 6, 0.15);
            --line-green: #06c755;
            --border: #2e2e38;
        }}
        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Hiragino Kaku Gothic ProN", "Noto Sans JP", sans-serif;
            background-color: var(--bg);
            color: var(--text);
            line-height: 1.7;
            padding: 24px 16px 48px;
        }}
        .container {{
            max-width: 500px;
            margin: 0 auto;
        }}
        .ref-notice {{
            background: rgba(245, 158, 11, 0.15);
            border: 1px solid #f59e0b;
            color: #fbbf24;
            font-size: 0.82rem;
            font-weight: 600;
            text-align: center;
            padding: 8px 12px;
            border-radius: 999px;
            margin-bottom: 16px;
        }}
        .ref-notice span {{
            font-family: monospace;
        }}
        .hero {{
            background: var(--card);
            border-radius: 20px;
            padding: 32px 22px;
            box-shadow: 0 12px 28px rgba(0, 0, 0, 0.35);
            border: 1px solid var(--border);
            text-align: center;
            margin-bottom: 20px;
        }}
        .reel-tag {{
            display: inline-block;
            background: var(--accent-light);
            color: #fbbf24;
            font-size: 0.78rem;
            font-weight: 700;
            padding: 4px 12px;
            border-radius: 999px;
            margin-bottom: 14px;
            white-space: nowrap;
        }}
        .hero h1 {{
            font-size: 1.42rem;
            font-weight: 800;
            line-height: 1.45;
            margin-bottom: 14px;
            letter-spacing: -0.02em;
            word-break: auto-phrase;
        }}
        .lead {{
            font-size: 0.94rem;
            color: #d1d5db;
            margin-bottom: 18px;
        }}
        .quota-box {{
            background: rgba(16, 185, 129, 0.08);
            border: 1px solid rgba(16, 185, 129, 0.35);
            border-radius: 14px;
            padding: 12px 16px;
            margin-bottom: 18px;
            text-align: left;
            font-size: 0.84rem;
        }}
        .quota-title {{
            font-size: 0.78rem;
            font-weight: 700;
            color: #34d399;
            margin-bottom: 6px;
        }}
        .quota-row {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            color: #e5e7eb;
            padding: 2px 0;
        }}
        .quota-row strong {{
            color: #ffffff;
            font-variant-numeric: tabular-nums;
        }}
        .hook-list {{
            background: rgba(255, 255, 255, 0.03);
            border: 1px solid var(--border);
            border-radius: 14px;
            padding: 16px 18px;
            margin-bottom: 24px;
            text-align: left;
            font-size: 0.88rem;
            color: #e5e7eb;
        }}
        .hook-list p + p {{
            margin-top: 8px;
        }}
        .cta-btn {{
            display: block;
            width: 100%;
            background: var(--line-green);
            color: #ffffff;
            text-decoration: none;
            font-size: 1.06rem;
            font-weight: 800;
            padding: 16px 20px;
            border-radius: 14px;
            box-shadow: 0 6px 18px rgba(6, 199, 85, 0.28);
            transition: transform 0.15s ease;
        }}
        .cta-btn:active {{
            transform: scale(0.98);
        }}
        .sub-note {{
            margin-top: 10px;
            font-size: 0.78rem;
            color: var(--muted);
        }}
        .referral-hint {{
            margin-top: 20px;
            background: rgba(245, 158, 11, 0.08);
            border: 1px dashed rgba(245, 158, 11, 0.35);
            border-radius: 12px;
            padding: 10px 14px;
            font-size: 0.82rem;
            font-weight: 600;
            color: #fbbf24;
        }}
        .referral-hint span {{
            display: block;
            font-size: 0.74rem;
            font-weight: 400;
            color: var(--muted);
            margin-top: 2px;
        }}
        .live-footer {{
            background: var(--card);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 12px 14px;
            font-size: 0.8rem;
            color: var(--muted);
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
        }}
        .live-left {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}
        .live-pill {{
            display: inline-flex;
            align-items: center;
            gap: 5px;
            background: #111827;
            color: #ffffff;
            font-size: 0.7rem;
            font-weight: 800;
            padding: 3px 8px;
            border-radius: 999px;
            letter-spacing: 0.05em;
            flex-shrink: 0;
            border: 1px solid var(--border);
        }}
        .live-dot {{
            width: 7px;
            height: 7px;
            border-radius: 50%;
            background-color: {live_badge_color};
        }}
        .live-text {{
            font-size: 0.78rem;
            color: var(--muted);
            line-height: 1.4;
        }}
    </style>
</head>
<body>
    <div class="container">
        {ref_banner_html}

        <section class="hero">
            <div class="reel-tag">🍶 破戒僧・一休宗純の草庵</div>
            <h1>煩悩も理屈も、<br>まずは一休にぶつけてみなされ。</h1>
            <p class="lead">
                ここは毎回リセットされる草庵じゃ。<br>
                ガチな相談は内緒で、前の恥も覚えとらん。<br>
                まずは使用例みたいにキャラになりきって遊んでみよ。
            </p>

            {quota_box_html}

            <div class="hook-list">
                <p>・相談や愚痴は内緒でそのまま投げ込む</p>
                <p>・見栄や言い訳キャラを演じて、SNSに貼って遊ぶ</p>
                <p>{period_hook}</p>
            </div>

            <a href="{html.escape(line_url)}" class="cta-btn">{cta_label}</a>
            <div class="sub-note">{sub_note_text}</div>

            <div class="referral-hint">
                🎁 気まぐれな一休さんのご縁で、紹介特典が舞い込むことも
                <span>※まずは自分の煩悩かキャラをぶつけるのが先じゃ</span>
            </div>
        </section>

        <footer class="live-footer">
            <div class="live-left">
                <span class="live-pill"><span class="live-dot"></span>LIVE</span>
                <span class="live-text">{live_status_text}</span>
            </div>
        </footer>
    </div>
</body>
</html>
"""
