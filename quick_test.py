"""
quick_test.py — اختبار سريع لجلب رسائل YouTube ورفعها لـ Supabase
"""
import requests, re, os, json
from datetime import datetime, timezone

VIDEO_ID = "6_9ZiuONXt0"
SUPA_URL = "https://amuopyagznrsyojqxaqp.supabase.co"
SUPA_KEY = "sb_publishable_VEEiRh3zLWxhzIwgJBcvLw_f0hABb0u"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

print("=" * 55)
print("🔬 اختبار: YouTube → Supabase")
print("=" * 55)

# ── الخطوة 1: الاتصال بـ YouTube ─────────────────────────
print("\n[1] جاري الاتصال بـ YouTube...")
try:
    r = requests.get(
        f"https://www.youtube.com/watch?v={VIDEO_ID}",
        headers=HEADERS,
        timeout=12,
    )
    print(f"    ✅ HTTP {r.status_code} | حجم الصفحة: {len(r.text):,} حرف")
    html = r.text
except Exception as e:
    print(f"    ❌ فشل الاتصال: {e}")
    exit(1)

# ── الخطوة 2: استخراج بيانات InnerTube ───────────────────
print("\n[2] استخراج بيانات API...")
key  = (re.search(r'"INNERTUBE_API_KEY"\s*:\s*"([^"]+)"', html) or [None,None])[1]
ver  = (re.search(r'"clientVersion"\s*:\s*"([^"]+)"',     html) or [None,"2.20240201"])[1]
cont = (re.search(r'"continuation"\s*:\s*"([^"]{20,})"',  html) or [None,None])[1]
vis  = (re.search(r'"visitorData"\s*:\s*"([^"]+)"',       html) or [None,""])[1]

print(f"    API Key:  {key[:20] if key else '❌ غير موجود'}...")
print(f"    Version:  {ver}")
print(f"    Cont:     {'✅ ' + cont[:30] + '...' if cont else '❌ غير موجود — البث غير نشط؟'}")

if not key or not cont:
    print("\n⚠️  البث غير نشط أو الفيديو منتهي. لا توجد رسائل للجلب.")
    exit(0)

# ── الخطوة 3: جلب الـ Live Chat ──────────────────────────
print("\n[3] جلب رسائل Live Chat...")
try:
    cr = requests.post(
        f"https://www.youtube.com/youtubei/v1/live_chat/get_live_chat?key={key}",
        json={
            "context": {
                "client": {"clientName": "WEB", "clientVersion": ver, "visitorData": vis}
            },
            "continuation": cont,
        },
        headers={"Content-Type": "application/json",
                 "X-YouTube-Client-Name": "1",
                 "X-YouTube-Client-Version": ver,
                 "Origin": "https://www.youtube.com",
                 "Referer": f"https://www.youtube.com/watch?v={VIDEO_ID}"},
        timeout=10,
    )
    print(f"    HTTP: {cr.status_code}")
    data = cr.json()
except Exception as e:
    print(f"    ❌ فشل جلب Chat: {e}")
    exit(1)

actions = data.get("continuationContents", {}).get("liveChatContinuation", {}).get("actions", [])
print(f"    الـ Actions المُستردة: {len(actions)}")

msgs = []
for a in actions:
    rd = a.get("addChatItemAction", {}).get("item", {}).get("liveChatTextMessageRenderer", {})
    if not rd:
        continue
    parts = []
    for run in rd.get("message", {}).get("runs", []):
        ep = run.get("navigationEndpoint", {}).get("urlEndpoint", {})
        parts.append(ep["url"] if ep and "url" in ep else run.get("text", ""))
    text = "".join(parts).strip()
    if not text:
        continue
    msgs.append({
        "youtube_id": rd.get("id", ""),
        "author":     rd.get("authorName", {}).get("simpleText", "Unknown"),
        "message":    text,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })

print(f"    ✅ رسائل مفيدة: {len(msgs)}")
for m in msgs[-5:]:
    print(f"       💬 {m['author']}: {m['message'][:60]}")

# ── الخطوة 4: الرفع إلى Supabase ─────────────────────────
print("\n[4] رفع إلى Supabase...")
if not msgs:
    print("    ⚠️  لا توجد رسائل للرفع")
else:
    try:
        sr = requests.post(
            f"{SUPA_URL}/rest/v1/comments",
            headers={
                "apikey":        SUPA_KEY,
                "Authorization": f"Bearer {SUPA_KEY}",
                "Content-Type":  "application/json",
                "Prefer":        "resolution=ignore-duplicates,return=minimal",
            },
            json=msgs,
            timeout=10,
        )
        if sr.status_code in (200, 201, 204):
            print(f"    ✅ تم الرفع بنجاح! ({len(msgs)} رسالة)")
        else:
            print(f"    ❌ Supabase {sr.status_code}: {sr.text[:120]}")
    except Exception as e:
        print(f"    ❌ خطأ Supabase: {e}")

# ── الخطوة 5: التحقق من أحدث رسالة في Supabase ───────────
print("\n[5] التحقق من أحدث رسالة في Supabase...")
try:
    vr = requests.get(
        f"{SUPA_URL}/rest/v1/comments?select=id,author,message&order=id.desc&limit=3",
        headers={"apikey": SUPA_KEY, "Authorization": f"Bearer {SUPA_KEY}"},
        timeout=10,
    )
    for m in vr.json():
        print(f"    [{m['id']}] {m['author']}: {m['message'][:60]}")
except Exception as e:
    print(f"    ❌ {e}")

print("\n" + "=" * 55)
print("✅ الاختبار انتهى")
