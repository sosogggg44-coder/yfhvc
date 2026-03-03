"""
اختبار عملي: جلب التعليقات الحديثة من YouTube ورفعها لـ Supabase
"""
import requests, re
from datetime import datetime, timezone

VIDEO_ID  = "6_9ZiuONXt0"
SUPA_URL  = "https://amuopyagznrsyojqxaqp.supabase.co"
SUPA_KEY  = "sb_publishable_VEEiRh3zLWxhzIwgJBcvLw_f0hABb0u"
HEADERS   = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/121.0.0.0"}

now = datetime.now(timezone.utc)
print(f"⏰ الوقت: {now.strftime('%Y-%m-%d %H:%M:%S')} UTC")
print("=" * 60)

# ── 1. YouTube: جلب التعليقات الحالية ──────────────────────────
print("\n[1] جلب التعليقات من YouTube...")
html = requests.get(f"https://www.youtube.com/watch?v={VIDEO_ID}", headers=HEADERS, timeout=15).text
key  = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', html).group(1)
ver  = re.search(r'"clientVersion":"([^"]+)"', html).group(1)
cont = re.search(r'"continuation":"([^"]{20,})"', html).group(1)

res  = requests.post(
    f"https://www.youtube.com/youtubei/v1/live_chat/get_live_chat?key={key}",
    json={"context": {"client": {"clientName": "WEB", "clientVersion": ver}}, "continuation": cont},
    timeout=12
).json()

yt_msgs = []
for a in res.get("continuationContents", {}).get("liveChatContinuation", {}).get("actions", []):
    item = a.get("addChatItemAction", {}).get("item", {}).get("liveChatTextMessageRenderer", {})
    if not item: continue
    ts_u = item.get("timestampUsec")
    dt   = datetime.fromtimestamp(int(ts_u)/1e6, tz=timezone.utc) if ts_u else now
    msg  = "".join(r.get("text","") for r in item.get("message",{}).get("runs",[]))
    auth = item.get("authorName", {}).get("simpleText", "?")
    if msg.strip():
        yt_msgs.append({"youtube_id": item["id"], "author": auth, "message": msg.strip(),
                        "created_at": dt.isoformat(), "_dt": dt})

yt_msgs.sort(key=lambda x: x["_dt"])
print(f"  📺 تم جلب {len(yt_msgs)} رسالة من YouTube")
if yt_msgs:
    newest = yt_msgs[-1]
    gap = int((now - newest["_dt"]).total_seconds())
    print(f"  🕐 أحدث رسالة: {newest['_dt'].strftime('%H:%M:%S')} ({gap}s ago)")
    print(f"  💬 {newest['author']}: {newest['message'][:50]}")

# ── 2. Supabase: جلب الـ IDs الموجودة ──────────────────────────
print("\n[2] جلب الرسائل الموجودة في Supabase...")
r2 = requests.get(
    f"{SUPA_URL}/rest/v1/comments?select=youtube_id,created_at&order=created_at.desc&limit=500",
    headers={"apikey": SUPA_KEY, "Authorization": f"Bearer {SUPA_KEY}"},
    timeout=10
)
db_data = r2.json()
db_ids  = {row["youtube_id"] for row in db_data}
print(f"  🗄️  Supabase يحتوي على {len(db_ids)} رسالة (أحدث 500)")
if db_data:
    latest_db = datetime.fromisoformat(db_data[0]["created_at"].replace("Z","+00:00"))
    db_gap = int((now - latest_db).total_seconds())
    print(f"  🕐 أحدث رسالة في Supabase: {latest_db.strftime('%H:%M:%S')} ({db_gap}s ago)")

# ── 3. المقارنة والرفع ─────────────────────────────────────────
print("\n[3] مقارنة ورفع الرسائل الجديدة...")
new_rows = [
    {k: v for k, v in m.items() if k != "_dt"}
    for m in yt_msgs
    if m["youtube_id"] not in db_ids
]

print(f"  🔍 رسائل موجودة في YouTube وغير موجودة في Supabase: {len(new_rows)}")

if new_rows:
    for m in new_rows:
        dt = datetime.fromisoformat(m["created_at"])
        gap = int((now - dt).total_seconds())
        print(f"     💬 [{dt.strftime('%H:%M:%S')}] ({gap}s ago) {m['author']}: {m['message'][:50]}")

    # رفع للـ Supabase
    r3 = requests.post(
        f"{SUPA_URL}/rest/v1/comments",
        headers={
            "apikey":        SUPA_KEY,
            "Authorization": f"Bearer {SUPA_KEY}",
            "Content-Type":  "application/json",
            "Prefer":        "resolution=ignore-duplicates,return=minimal",
        },
        json=new_rows, timeout=10
    )
    if r3.status_code in (200, 201, 204):
        print(f"\n  ✅ تم رفع {len(new_rows)} رسالة جديدة بنجاح إلى Supabase!")
    else:
        print(f"\n  ❌ فشل الرفع: {r3.status_code} — {r3.text[:100]}")
else:
    print("  ✅ Supabase محدّثة بالكامل — لا توجد رسائل جديدة يستلزم رفعها")

# ── 4. فحص بعد الرفع ──────────────────────────────────────────
print("\n[4] التحقق النهائي: أحدث رسائل في Supabase الآن:")
r4 = requests.get(
    f"{SUPA_URL}/rest/v1/comments?select=created_at,author,message&order=created_at.desc&limit=5",
    headers={"apikey": SUPA_KEY, "Authorization": f"Bearer {SUPA_KEY}"},
    timeout=10
)
final = r4.json()
for row in final:
    dt  = datetime.fromisoformat(row["created_at"].replace("Z","+00:00"))
    gap = int((now - dt).total_seconds())
    print(f"  [{dt.strftime('%H:%M:%S')}] ({gap:>4}s ago) {row['author']}: {row['message'][:45]}")

print("\n" + "=" * 60)
print("انتهى الاختبار.")
