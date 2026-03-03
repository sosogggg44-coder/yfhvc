"""
🏰 VRTICS Fortress Daemon — النسخة الاحترافية المنقحة
الوظيفة: مزامنة لحظية، تتبع الحذف، تعافي ذاتي، ومقاومة الحظر.
"""
import requests, re, time, os, sys
from datetime import datetime, timezone
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# الإعدادات الأساسية
VIDEO_ID = "6_9ZiuONXt0"
SUPA_URL = "https://amuopyagznrsyojqxaqp.supabase.co"
SUPA_KEY = "sb_publishable_VEEiRh3zLWxhzIwgJBcvLw_f0hABb0u"
LOG_FILE = "fortress.log"
DELETED_PREFIX = "🗑️ [محذوف] "

# إعداد Session مع نظام إعادة محاولة تلقائي
session = requests.Session()
retries = Retry(total=5, backoff_factor=1, status_forcelist=[500, 502, 503, 504])
session.mount("https://", HTTPAdapter(max_retries=retries))

def log(msg, level="INFO"):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] [{level}] {msg}"
    print(line)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except: pass

def push_to_supabase(table, data, mode="INSERT"):
    """دفع البيانات لـ Supabase (إدراج أو تحديث)"""
    if not data: return 0
    headers = {
        "apikey": SUPA_KEY,
        "Authorization": f"Bearer {SUPA_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=ignore-duplicates,return=minimal" if mode == "INSERT" else "return=minimal"
    }
    try:
        if mode == "INSERT":
            r = session.post(f"{SUPA_URL}/rest/v1/{table}", headers=headers, json=data, timeout=10)
        else: # UPDATE (for deletions)
            # التحديث يتطلب youtube_id محدد
            youtube_id = data.get("youtube_id")
            r = session.patch(f"{SUPA_URL}/rest/v1/{table}?youtube_id=eq.{youtube_id}", headers=headers, json=data, timeout=10)
        
        if r.status_code in (200, 201, 204):
            return len(data) if isinstance(data, list) else 1
        return 0
    except Exception as e:
        log(f"Supabase Error ({mode}): {e}", "ERROR")
        return 0

def get_config():
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"}
    try:
        r = session.get(f"https://www.youtube.com/watch?v={VIDEO_ID}", headers=headers, timeout=15)
        if r.status_code == 429: return "WAIT", None, None, None
        
        html = r.text
        key = (re.search(r'"INNERTUBE_API_KEY"\s*:\s*"([^"]+)"', html) or [None,None])[1]
        ver = (re.search(r'"clientVersion"\s*:\s*"([^"]+)"', html) or [None,"2.20240301"])[1]
        vis = (re.search(r'"visitorData"\s*:\s*"([^"]+)"', html) or [None,""])[1]
        
        cont = None
        patterns = [
            r'"invalidationContinuationData"\s*:\s*\{[^}]{0,300}?"continuation"\s*:\s*"([^"]+)"',
            r'"timedContinuationData"\s*:\s*\{[^}]{0,300}?"continuation"\s*:\s*"([^"]+)"',
            r'"continuation"\s*:\s*"([^"]{20,})"',
        ]
        for p in patterns:
            m = re.search(p, html)
            if m and len(m[1]) > 20:
                cont = m[1]; break
        return key, ver, vis, cont
    except Exception as e:
        log(f"Config Error: {e}", "ERROR")
        return None, None, None, None

def process_actions(actions):
    """تحليل الحركات: رسائل جديدة أو حذف"""
    new_msgs = []
    deletions = []
    
    for a in actions:
        # 1. رسالة جديدة
        if "addChatItemAction" in a:
            rd = a["addChatItemAction"].get("item", {}).get("liveChatTextMessageRenderer", {})
            if not rd: continue
            
            parts = []
            for run in rd.get("message", {}).get("runs", []):
                ep = run.get("navigationEndpoint", {}).get("urlEndpoint", {})
                parts.append(ep["url"] if ep and "url" in ep else run.get("text", ""))
            
            text = "".join(parts).strip()
            if not text: continue
            
            ts = rd.get("timestampUsec")
            created = datetime.fromtimestamp(int(ts)/1e6, tz=timezone.utc).isoformat() if ts else datetime.now(timezone.utc).isoformat()
            
            new_msgs.append({
                "youtube_id": rd.get("id", ""),
                "author": rd.get("authorName", {}).get("simpleText", "Unknown"),
                "message": text,
                "created_at": created
            })
            
        # 2. حذف رسالة
        elif "markChatItemAsDeletedAction" in a:
            target_id = a["markChatItemAsDeletedAction"].get("targetItemId")
            if target_id:
                deletions.append(target_id)
                
    return new_msgs, deletions

# ── المزامنة الرئيسية ─────────────────────────────────────
def start_fortress():
    log("🏰 Fortress Engine Starting...")
    seen_ids = set()
    key, ver, vis, cont = None, None, None, None
    backoff = 1
    
    while True:
        try:
            if not cont:
                log("🔄 Initializing YouTube Connection...")
                key, ver, vis, cont = get_config()
                if key == "WAIT":
                    log(f"⚠️ Throttled by YouTube. Sleeping {backoff*60}s...", "WARN")
                    time.sleep(min(backoff * 60, 1800))
                    backoff *= 2
                    cont = None; continue
                
                if not cont:
                    log("📭 Stream offline or error. Retrying in 30s...")
                    time.sleep(30); continue
                
                backoff = 1
                log("✅ Connection Established")

            # جلب البيانات
            payload = {
                "context": {"client": {"clientName": "WEB", "clientVersion": ver, "visitorData": vis}},
                "continuation": cont
            }
            headers = {"Content-Type": "application/json", "X-YouTube-Client-Name": "1", "X-YouTube-Client-Version": ver, "Origin": "https://www.youtube.com"}
            
            r = session.post(f"https://www.youtube.com/youtubei/v1/live_chat/get_live_chat?key={key}", json=payload, headers=headers, timeout=10)
            
            if r.status_code != 200:
                log(f"YouTube Error {r.status_code}. Re-initializing...", "ERROR")
                cont = None; time.sleep(5); continue
            
            data = r.json()
            chat = data.get("continuationContents", {}).get("liveChatContinuation", {})
            
            # استخراج الرسائل والحذف
            new_msgs, deletions = process_actions(chat.get("actions", []))
            
            # معالجة الرسائل الجديدة
            to_push = [m for m in new_msgs if m["youtube_id"] not in seen_ids]
            if to_push:
                saved = push_to_supabase("comments", to_push, mode="INSERT")
                if saved:
                    for m in to_push:
                        seen_ids.add(m["youtube_id"])
                        log(f"💬 {m['author']}: {m['message'][:50]}")
                    log(f"🚀 Pushed {saved} new messages")

            # معالجة الحذف
            for d_id in deletions:
                # تحديث في قاعدة البيانات ليظهر كـ [محذوف]
                # ملاحظة: سكريبت الحذف يبحث عن youtube_id ويحدث الرسالة
                updated = push_to_supabase("comments", {"youtube_id": d_id, "message": f"{DELETED_PREFIX} [محتوى تمت إزالته]"}, mode="UPDATE")
                if updated:
                    log(f"🗑️ Message Deleted: {d_id}", "WARN")

            # تحديث الـ Token التالي
            next_cont = None
            for c in chat.get("continuations", []):
                for k in ("timedContinuationData", "invalidationContinuationData", "reloadContinuationData"):
                    if k in c:
                        next_cont = c[k].get("continuation")
                        break
                if next_cont: break
            
            cont = next_cont
            
            # تنظيف الذاكرة دورياً
            if len(seen_ids) > 2000:
                seen_ids = set(list(seen_ids)[-1000:])
            
            time.sleep(0.5) # سرعة عالية

        except Exception as e:
            log(f"General Loop Error: {e}", "CRITICAL")
            time.sleep(10)
            cont = None

if __name__ == "__main__":
    start_fortress()
