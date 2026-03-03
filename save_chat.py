"""
save_chat.py — محرك المزامنة "الحصن" (Fortress V4)
يجلب تعليقات البث المباشر من يوتيوب ويحفظها في Supabase.

المميزات:
- يعمل إلى الأبد (while True) بدون حد زمني
- ترميم الروابط الكاملة (URL Restoration)
- تجميع النصوص الطويلة بالكامل (Full Reconstruction)
- ذاكرة الجلسة (Session Persistence) - لا فجوات عند إعادة التشغيل
- قفل الأمان (Instance Lock) - نسخة واحدة فقط
- تجديد تلقائي للـ Token عند الركود
- التشغيل: python save_chat.py
"""

import requests
import re
import time
import os
import json
import sys
from datetime import datetime, timezone

# ── إعدادات ──────────────────────────────────────────────────────
VIDEO_ID     = "6_9ZiuONXt0"
SUPA_URL     = os.getenv("SUPABASE_URL", "https://amuopyagznrsyojqxaqp.supabase.co")
SUPA_KEY     = os.getenv("SUPABASE_KEY", "sb_publishable_VEEiRh3zLWxhzIwgJBcvLw_f0hABb0u")
POLL_SEC     = 0.3    # مسح نانو
DEFAULT_POLL = 2
MIN_POLL     = 2
STALE_LIMIT  = 300    # دورات ركود قبل تجديد التوكن
SESSION_FILE = "session.json"
LOCK_FILE    = "sync.lock"

HEADERS = {
    "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


# ── Supabase ──────────────────────────────────────────────────────
def push_to_supabase(rows):
    """رفع الرسائل إلى Supabase، تجاهل المكررات تلقائياً."""
    if not rows:
        return
    try:
        r = requests.post(
            f"{SUPA_URL}/rest/v1/comments",
            headers={
                "apikey":        SUPA_KEY,
                "Authorization": f"Bearer {SUPA_KEY}",
                "Content-Type":  "application/json",
                "Prefer":        "resolution=ignore-duplicates,return=minimal",
            },
            json=rows,
            timeout=10,
        )
        ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
        if r.status_code in (200, 201, 204, 409):
            print(f"  ✅ [{ts}] Supabase ← {len(rows)} رسالة جديدة")
        else:
            print(f"  ⚠️  [{ts}] Supabase {r.status_code}: {r.text[:120]}")
    except Exception as e:
        print(f"  ❌ Supabase خطأ: {e}")

DELETED_PREFIX = "🗑️ [محذوف] "

def mark_deleted_in_supabase(deleted_ids):
    """تحديث نص الرسالة المحذوفة بإضافة علامة حذف في البداية."""
    if not deleted_ids:
        return
    for msg_id in deleted_ids:
        try:
            r = requests.get(
                f"{SUPA_URL}/rest/v1/comments?youtube_id=eq.{msg_id}&select=message",
                headers={"apikey": SUPA_KEY, "Authorization": f"Bearer {SUPA_KEY}"},
                timeout=5,
            )
            if r.status_code != 200 or not r.json():
                continue
            orig = r.json()[0].get("message", "")
            if orig.startswith(DELETED_PREFIX):
                continue

            rp = requests.patch(
                f"{SUPA_URL}/rest/v1/comments?youtube_id=eq.{msg_id}",
                headers={
                    "apikey":        SUPA_KEY,
                    "Authorization": f"Bearer {SUPA_KEY}",
                    "Content-Type":  "application/json",
                    "Prefer":        "return=minimal",
                },
                json={"message": f"{DELETED_PREFIX}{orig}"},
                timeout=5,
            )
            ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
            if rp.status_code in (200, 204):
                print(f"  🗑️  [{ts}] تم تعليم رسالة كمحذوفة: {orig[:30]}...")
            else:
                print(f"  ⚠️  mark_deleted {rp.status_code}: {rp.text[:80]}")
        except Exception as e:
            print(f"  ⚠️  mark_deleted خطأ: {e}")


# ── YouTube InnerTube ─────────────────────────────────────────────
def get_initial_config(video_id):
    """جلب API key, clientVersion, وأول continuation token من صفحة الفيديو."""
    try:
        r = requests.get(
            f"https://www.youtube.com/watch?v={video_id}",
            headers=HEADERS,
            timeout=15,
        )
        html = r.text
        key  = (re.search(r'"INNERTUBE_API_KEY"\s*:\s*"([^"]+)"', html) or [None, None])[1]
        ver  = (re.search(r'"clientVersion"\s*:\s*"([^"]+)"',     html) or [None, "2.20240201.00.00"])[1]
        cont = (re.search(r'"continuation"\s*:\s*"([^"]{20,})"',  html) or [None, None])[1]
        return key, ver, cont
    except Exception as e:
        print(f"❌ فشل جلب إعدادات YouTube: {e}")
        return None, None, None


def parse_response(data):
    """
    تحليل استجابة get_live_chat — Fortress V4.
    يُرجع: (قائمة الرسائل, IDs المحذوفة, continuation التالي, poll_delay)
    """
    chat = data.get("continuationContents", {}).get("liveChatContinuation", {})
    actions = chat.get("actions", [])

    messages = []
    deleted_ids = []
    for a in actions:
        # ── رسالة جديدة (ترميم الروابط والنصوص الطويلة) ──
        renderer = (
            a.get("addChatItemAction", {})
             .get("item", {})
             .get("liveChatTextMessageRenderer", {})
        )
        if renderer:
            msg_id = renderer.get("id", "")
            author = renderer.get("authorName", {}).get("simpleText", "Unknown")

            # ترميم كامل: نص + روابط كاملة
            parts = []
            for run in renderer.get("message", {}).get("runs", []):
                # إذا كانت الرسالة تحتوي على رابط، نسحب الرابط الأصلي الكامل
                endpoint = run.get("navigationEndpoint", {}).get("urlEndpoint", {})
                if endpoint and "url" in endpoint:
                    parts.append(endpoint["url"])
                else:
                    parts.append(run.get("text", ""))

            text = "".join(parts).strip()

            ts_usec = renderer.get("timestampUsec")
            if ts_usec:
                created_at = datetime.fromtimestamp(
                    int(ts_usec) / 1_000_000, tz=timezone.utc
                ).isoformat()
            else:
                created_at = datetime.now(timezone.utc).isoformat()

            if msg_id and text:
                messages.append({
                    "youtube_id": msg_id,
                    "author":     author,
                    "message":    text,
                    "created_at": created_at,
                })
            continue

        # ── رسالة محذوفة ──
        deleted_id = (
            a.get("markChatItemDeletedAction", {})
             .get("targetItemId", "")
        )
        if deleted_id:
            deleted_ids.append(deleted_id)

    # ── Continuation التالي + timeoutMs ──────────────────────────
    next_cont  = None
    poll_delay = DEFAULT_POLL

    conts = chat.get("continuations", [])
    if conts:
        c = conts[0]
        for key in ("timedContinuationData", "invalidationContinuationData",
                    "reloadContinuationData", "liveChatReplayContinuationData"):
            if key in c:
                next_cont = c[key].get("continuation")
                timeout_ms = c[key].get("timeoutMs", DEFAULT_POLL * 1000)
                poll_delay = max(timeout_ms / 1000, MIN_POLL)
                break

    return messages, deleted_ids, next_cont, poll_delay


def fetch_live_chat(api_key, client_ver, continuation):
    """استعلام get_live_chat وإرجاع (رسائل, IDs محذوفة, continuation تالي, poll_delay)."""
    url = (
        f"https://www.youtube.com/youtubei/v1/live_chat/get_live_chat"
        f"?key={api_key}"
    )
    payload = {
        "context": {
            "client": {"clientName": "WEB", "clientVersion": client_ver}
        },
        "continuation": continuation,
    }
    try:
        r = requests.post(
            url,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=12,
        )
        if r.status_code != 200:
            print(f"  ⚠️  YouTube API {r.status_code}")
            return [], [], None, DEFAULT_POLL
        return parse_response(r.json())
    except Exception as e:
        print(f"  ⚠️  fetch_live_chat خطأ: {e}")
        return [], [], None, DEFAULT_POLL


def get_supabase_latest_ids():
    """جلب آخر 500 youtube_id محفوظة في Supabase لتجنب المكررات."""
    try:
        r = requests.get(
            f"{SUPA_URL}/rest/v1/comments?select=youtube_id&order=created_at.desc&limit=500",
            headers={
                "apikey":        SUPA_KEY,
                "Authorization": f"Bearer {SUPA_KEY}",
            },
            timeout=10,
        )
        if r.status_code == 200:
            return {row["youtube_id"] for row in r.json()}
    except Exception as e:
        print(f"  ⚠️  جلب IDs من Supabase فشل: {e}")
    return set()


# ── إدارة الجلسة (Fortress State) ────────────────────────────────
def save_session(api_key, client_ver, continuation):
    """حفظ حالة الجلسة لمنع الفجوات."""
    try:
        data = {
            "api_key": api_key,
            "client_ver": client_ver,
            "continuation": continuation,
            "timestamp": time.time()
        }
        with open(SESSION_FILE, "w") as f:
            json.dump(data, f)
    except:
        pass


def load_session():
    """تحميل آخر جلسة مخزنة."""
    if os.path.exists(SESSION_FILE):
        try:
            with open(SESSION_FILE, "r") as f:
                return json.load(f)
        except:
            pass
    return None


# ── المحرك الرئيسي ────────────────────────────────────────────────
def main():
    # ── قفل النسخة الثانية ──
    if os.path.exists(LOCK_FILE):
        if time.time() - os.path.getmtime(LOCK_FILE) < 60:
            print("❌ هناك نسخة أخرى تعمل بالفعل (sync.lock). تم الإيقاف.")
            sys.exit(1)

    with open(LOCK_FILE, "w") as f:
        f.write(str(os.getpid()))

    try:
        print(f"🏰 [FORTRESS V4] نشط | فيديو: {VIDEO_ID}")

        # محاولة استرجاع الجلسة السابقة
        session = load_session()
        if session and (time.time() - session["timestamp"] < 3600):
            print("🔄 استعادة الجلسة السابقة من session.json...")
            api_key, client_ver, cont = session["api_key"], session["client_ver"], session["continuation"]
        else:
            api_key, client_ver, cont = get_initial_config(VIDEO_ID)

        if not api_key or not cont:
            print("❌ فشل الاتصال الأولي — تأكد من الإنترنت")
            return

        seen_ids = get_supabase_latest_ids()
        print(f"✔  نظام الحماية نشط | {len(seen_ids)} رسالة في الذاكرة")

        start_time   = time.time()
        total_sent   = 0
        cycle        = 0
        stale_cycles = 0

        while True:  # يعمل إلى الأبد
            cycle += 1

            # تحديث ملف القفل لإثبات أننا "أحياء"
            if cycle % 10 == 0:
                with open(LOCK_FILE, "w") as f:
                    f.write(str(os.getpid()))

            messages, deleted_ids, next_cont, poll_delay = fetch_live_chat(api_key, client_ver, cont)
            if next_cont:
                cont = next_cont
                save_session(api_key, client_ver, cont)  # حفظ الجلسة فورياً

            if deleted_ids:
                mark_deleted_in_supabase(deleted_ids)

            new_rows = [m for m in messages if m["youtube_id"] not in seen_ids]

            if new_rows:
                stale_cycles = 0
                for m in new_rows:
                    seen_ids.add(m["youtube_id"])
                    print(f"  💬 {m['author']}: {m['message'][:80]}")

                push_to_supabase(new_rows)
                total_sent += len(new_rows)
            else:
                stale_cycles += 1
                if stale_cycles % 100 == 0:
                    elapsed = time.time() - start_time
                    print(f"  📭 دورة فارغة [{cycle}] | stale:{stale_cycles} | {elapsed:.0f}s")

                # تجديد Token عند الركود الطويل
                if stale_cycles >= STALE_LIMIT:
                    print(f"  🔄 تجديد الجلسة (Token Refresh)...")
                    new_key, new_ver, new_cont = get_initial_config(VIDEO_ID)
                    if new_cont:
                        api_key, client_ver, cont = new_key, new_ver, new_cont
                        stale_cycles = 0
                        print("  ✅ Token جديد — متابعة")
                    else:
                        print("  ⚠️  فشل جلب Token جديد — انتظار 30s...")
                        time.sleep(30)

            if len(seen_ids) > 5000:
                seen_ids = set(list(seen_ids)[-1000:])

            time.sleep(POLL_SEC)

    finally:
        if os.path.exists(LOCK_FILE):
            os.remove(LOCK_FILE)


if __name__ == "__main__":
    main()
