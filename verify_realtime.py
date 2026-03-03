"""
فحص عميق: هل الرسائل حقاً حية؟
يقارن timestamp أحدث رسالة في Supabase مع الوقت الحالي
"""
import requests
import re
import json
from datetime import datetime, timezone, timedelta

SUPA_URL = "https://amuopyagznrsyojqxaqp.supabase.co"
SUPA_KEY = "sb_publishable_VEEiRh3zLWxhzIwgJBcvLw_f0hABb0u"
VIDEO_ID = "6_9ZiuONXt0"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
}

now = datetime.now(timezone.utc)
print(f"⏰ الوقت الحالي (UTC): {now.strftime('%Y-%m-%d %H:%M:%S')}")
print("=" * 60)

# ── 1. فحص Supabase: أحدث رسالة ─────────────────────────────
print("\n[1] أحدث 5 رسائل في Supabase:")
r = requests.get(
    f"{SUPA_URL}/rest/v1/comments?select=created_at,author,message&order=created_at.desc&limit=5",
    headers={"apikey": SUPA_KEY, "Authorization": f"Bearer {SUPA_KEY}"},
    timeout=10
)
rows = r.json()
latest_ts = None
for row in rows:
    ts = row.get("created_at", "")
    author = row.get("author", "?")
    msg = row.get("message", "")[:30]
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None
    age = (now - dt).total_seconds() if dt else None
    age_str = f"({age:.0f}s ago)" if age else ""
    print(f"  [{ts[:19]}] {author}: {msg} {age_str}")
    if not latest_ts:
        latest_ts = dt

if latest_ts:
    gap = (now - latest_ts).total_seconds()
    print(f"\n📊 الفجوة بين أحدث رسالة والآن: {gap:.0f} ثانية ({gap/60:.1f} دقيقة)")
    if gap < 30:
        print("  ✅ REAL-TIME: الرسائل تصل خلال 30 ثانية — النظام يعمل بشكل ممتاز!")
    elif gap < 120:
        print("  ⚠️  DELAYED: الرسائل متأخرة 1-2 دقيقة — قد يكون هناك تأخير في البث")
    elif gap < 600:
        print("  ❌ STALE: الرسائل قديمة (2-10 دقائق) — مشكلة في الـ continuation")
    else:
        print(f"  ❌ VERY STALE: الرسائل قديمة جداً ({gap/3600:.1f} ساعة) — السكريبت لا يعمل")

# ── 2. فحص YouTube مباشرة: timestamp أحدث رسالة حية ──────────
print("\n[2] الرسائل الحالية على YouTube مباشرة:")
try:
    r2 = requests.get(f"https://www.youtube.com/watch?v={VIDEO_ID}", headers=HEADERS, timeout=15)
    html = r2.text
    key = (re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', html) or [None,None])[1]
    ver = (re.search(r'"clientVersion":"([^"]+)"', html) or [None,"2.20240201"])[1]
    cont = (re.search(r'"continuation":"([^"]{20,})"', html) or [None,None])[1]

    api_res = requests.post(
        f"https://www.youtube.com/youtubei/v1/live_chat/get_live_chat?key={key}",
        json={"context": {"client": {"clientName": "WEB", "clientVersion": ver}}, "continuation": cont},
        timeout=10
    )
    data = api_res.json()
    actions = data.get("continuationContents", {}).get("liveChatContinuation", {}).get("actions", [])

    yt_timestamps = []
    for a in actions:
        item = a.get("addChatItemAction", {}).get("item", {}).get("liveChatTextMessageRenderer", {})
        if item:
            ts_usec = item.get("timestampUsec")
            author = item.get("authorName", {}).get("simpleText", "?")
            msg = "".join(x.get("text","") for x in item.get("message",{}).get("runs",[]))[:30]
            if ts_usec:
                dt = datetime.fromtimestamp(int(ts_usec)/1e6, tz=timezone.utc)
                age = (now - dt).total_seconds()
                yt_timestamps.append(dt)
                print(f"  [{dt.strftime('%H:%M:%S')}] {author}: {msg} ({age:.0f}s ago)")

    if yt_timestamps:
        newest_yt = max(yt_timestamps)
        oldest_yt = min(yt_timestamps)
        gap_newest = (now - newest_yt).total_seconds()
        print(f"\n📊 أحدث رسالة على YouTube: {gap_newest:.0f} ثانية ago")
        print(f"   أقدم رسالة في هذه الدفعة: {(now - oldest_yt).total_seconds():.0f} ثانية ago")

        # الفجوة بين Supabase و YouTube
        if latest_ts and yt_timestamps:
            sync_gap = (newest_yt - latest_ts).total_seconds()
            if sync_gap > 0:
                print(f"\n⚠️  فجوة المزامنة: أحدث رسالة على YouTube أحدث بـ {sync_gap:.0f}s من Supabase")
            else:
                print(f"\n✅ Supabase متزامنة مع YouTube (فجوة: {abs(sync_gap):.0f}s)")
    else:
        print("  (لا توجد رسائل في هذه الدفعة من YouTube)")

    # نوع الـ continuation المستخدم
    conts = data.get("continuationContents", {}).get("liveChatContinuation", {}).get("continuations", [])
    if conts:
        cont_type = list(conts[0].keys())[0]
        timeout_ms = conts[0].get(cont_type, {}).get("timeoutMs", "?")
        print(f"\n📡 نوع الـ continuation: {cont_type}")
        print(f"   polling interval: {timeout_ms}ms")

except Exception as e:
    print(f"  ❌ خطأ: {e}")

print("\n" + "=" * 60)
print("انتهى الفحص العميق.")
