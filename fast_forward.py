"""
fast_forward.py — يتتبع سلسلة الـ continuation للوصول لأحدث الرسائل الحقيقية
"""
import requests, re, time
from datetime import datetime, timezone

VIDEO_ID = "6_9ZiuONXt0"
SUPA_URL = "https://amuopyagznrsyojqxaqp.supabase.co"
SUPA_KEY = "sb_publishable_VEEiRh3zLWxhzIwgJBcvLw_f0hABb0u"
HEADERS  = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

def push(rows):
    if not rows: return 0
    r = requests.post(
        f"{SUPA_URL}/rest/v1/comments",
        headers={"apikey": SUPA_KEY, "Authorization": f"Bearer {SUPA_KEY}",
                 "Content-Type": "application/json",
                 "Prefer": "resolution=ignore-duplicates,return=minimal"},
        json=rows, timeout=10
    )
    return len(rows) if r.status_code in (200,201,204) else 0

def get_saved_ids():
    r = requests.get(
        f"{SUPA_URL}/rest/v1/comments?select=youtube_id&order=id.desc&limit=500",
        headers={"apikey": SUPA_KEY, "Authorization": f"Bearer {SUPA_KEY}"},
        timeout=10
    )
    return {m["youtube_id"] for m in r.json()}

def get_config():
    r = requests.get(f"https://www.youtube.com/watch?v={VIDEO_ID}", headers=HEADERS, timeout=15)
    html = r.text
    key = (re.search(r'"INNERTUBE_API_KEY"\s*:\s*"([^"]+)"', html) or [None,None])[1]
    ver = (re.search(r'"clientVersion"\s*:\s*"([^"]+)"', html) or [None,"2.20240201"])[1]
    vis = (re.search(r'"visitorData"\s*:\s*"([^"]+)"', html) or [None,""])[1]
    patterns = [
        r'"invalidationContinuationData"\s*:\s*\{[^}]{0,300}?"continuation"\s*:\s*"([^"]+)"',
        r'"timedContinuationData"\s*:\s*\{[^}]{0,300}?"continuation"\s*:\s*"([^"]+)"',
        r'"continuation"\s*:\s*"([^"]{20,})"',
    ]
    cont = None
    for p in patterns:
        m = re.search(p, html)
        if m and len(m[1]) > 20:
            cont = m[1]; break
    return key, ver, vis, cont

def fetch(key, ver, vis, cont):
    r = requests.post(
        f"https://www.youtube.com/youtubei/v1/live_chat/get_live_chat?key={key}",
        json={"context": {"client": {"clientName":"WEB","clientVersion":ver,"visitorData":vis}},
              "continuation": cont},
        headers={"Content-Type":"application/json","Origin":"https://www.youtube.com",
                 "X-YouTube-Client-Name":"1","X-YouTube-Client-Version":ver},
        timeout=10
    )
    if r.status_code != 200: return [], None
    data = r.json()
    chat = data.get("continuationContents",{}).get("liveChatContinuation",{})
    msgs = []
    for a in chat.get("actions",[]):
        rd = a.get("addChatItemAction",{}).get("item",{}).get("liveChatTextMessageRenderer",{})
        if not rd: continue
        parts = []
        for run in rd.get("message",{}).get("runs",[]):
            ep = run.get("navigationEndpoint",{}).get("urlEndpoint",{})
            parts.append(ep["url"] if ep and "url" in ep else run.get("text",""))
        text = "".join(parts).strip()
        if not text: continue
        ts = rd.get("timestampUsec")
        created = datetime.fromtimestamp(int(ts)/1e6, tz=timezone.utc).isoformat() if ts else datetime.now(timezone.utc).isoformat()
        msgs.append({"youtube_id": rd.get("id",""), "author": rd.get("authorName",{}).get("simpleText","?"), "message": text, "created_at": created})
    next_cont = None
    for c in chat.get("continuations",[]):
        for k in ("timedContinuationData","invalidationContinuationData","reloadContinuationData"):
            if k in c:
                next_cont = c[k].get("continuation"); break
        if next_cont: break
    return msgs, next_cont

print("="*55)
print("⏩ Fast-Forward — جلب أحدث الرسائل الحقيقية")
print("="*55)

key, ver, vis, cont = get_config()
if not cont:
    print("❌ البث غير نشط"); exit()
print(f"✅ متصل | ver: {ver}")

seen = get_saved_ids()
print(f"📦 {len(seen)} ID محفوظ في Supabase")

total_new = 0
print("\n⏩ Fast-Forward (حد أقصى 20 دورة):")
for i in range(20):
    msgs, next_cont = fetch(key, ver, vis, cont)
    new = [m for m in msgs if m["youtube_id"] and m["youtube_id"] not in seen]
    for m in new: seen.add(m["youtube_id"])
    saved = push(new) if new else 0
    total_new += saved
    status = f"+{len(new)} جديدة ✅" if new else "📭 لا جديد"
    print(f"  [{i+1}] {len(msgs)} رسالة | {status}")
    if next_cont: cont = next_cont
    else: print("  ⚠️  لا continuation — توقف"); break
    time.sleep(0.5)

print(f"\n📊 إجمالي ما حُفظ: {total_new} رسالة جديدة")
print("\n🔍 أحدث 10 رسائل في Supabase الآن:")
r = requests.get(f"{SUPA_URL}/rest/v1/comments?select=id,author,message&order=id.desc&limit=10",
                 headers={"apikey":SUPA_KEY,"Authorization":f"Bearer {SUPA_KEY}"}, timeout=10)
for m in r.json():
    print(f"  [{m['id']}] {m['author']}: {m['message'][:60]}")
print("="*55)
