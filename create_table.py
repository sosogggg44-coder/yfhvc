"""
create_table.py — ينشئ جدول chat_live في Supabase
"""
import requests

SUPA_URL = "https://amuopyagznrsyojqxaqp.supabase.co"
SUPA_KEY = "sb_publishable_VEEiRh3zLWxhzIwgJBcvLw_f0hABb0u"

H = {
    "apikey": SUPA_KEY,
    "Authorization": f"Bearer {SUPA_KEY}",
    "Content-Type": "application/json"
}

# إنشاء الجدول عبر SQL
sql = """
CREATE TABLE IF NOT EXISTS chat_live (
    id          BIGSERIAL PRIMARY KEY,
    youtube_id  TEXT UNIQUE NOT NULL,
    author      TEXT,
    message     TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chat_live_id ON chat_live(id DESC);
CREATE INDEX IF NOT EXISTS idx_chat_live_youtube_id ON chat_live(youtube_id);
"""

r = requests.post(
    f"{SUPA_URL}/rest/v1/rpc/exec_sql",
    headers=H,
    json={"query": sql},
    timeout=15
)
print(f"Create table: {r.status_code} | {r.text[:200]}")

# اختبار: إضافة رسالة تجريبية
test = [{
    "youtube_id": "test-001",
    "author": "Test",
    "message": "جدول جديد يعمل! ✅",
    "created_at": "2026-03-03T02:36:00+00:00"
}]
r2 = requests.post(
    f"{SUPA_URL}/rest/v1/chat_live",
    headers={**H, "Prefer": "resolution=ignore-duplicates,return=minimal"},
    json=test,
    timeout=10
)
print(f"Test insert: {r2.status_code} | {r2.text[:100]}")

# قراءة
r3 = requests.get(
    f"{SUPA_URL}/rest/v1/chat_live?select=id,author,message&order=id.desc&limit=5",
    headers=H, timeout=10
)
print(f"Read: {r3.status_code}")
for m in r3.json():
    print(f"  [{m['id']}] {m['author']}: {m['message']}")
