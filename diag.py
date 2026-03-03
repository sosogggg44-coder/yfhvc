import requests
import pytchat
import time
import os
from datetime import datetime, timezone

# Configuration
VIDEO_ID = "6_9ZiuONXt0"
SUPA_URL = "https://amuopyagznrsyojqxaqp.supabase.co"
SUPA_KEY = "sb_publishable_VEEiRh3zLWxhzIwgJBcvLw_f0hABb0u"

def check_supabase():
    print("\n🔍 Checking Supabase Connectivity...")
    try:
        r = requests.get(
            f"{SUPA_URL}/rest/v1/comments?select=count",
            headers={
                "apikey": SUPA_KEY,
                "Authorization": f"Bearer {SUPA_KEY}"
            },
            timeout=10
        )
        if r.status_code == 200:
            print(f"✅ Supabase is REACHABLE. (Status: {r.status_code})")
            return True
        else:
            print(f"❌ Supabase error {r.status_code}: {r.text[:200]}")
            return False
    except Exception as e:
        print(f"❌ Supabase connection FAILED: {e}")
        return False

def check_youtube():
    print(f"\n📺 Checking YouTube Live Chat (ID: {VIDEO_ID})...")
    try:
        chat = pytchat.create(video_id=VIDEO_ID)
        if chat.is_alive():
            print("✅ YouTube Chat connection is ALIVE.")
            print("⏳ Waiting 10s for potential messages...")
            start = time.time()
            count = 0
            while time.time() - start < 10:
                for c in chat.get().sync_items():
                    print(f"   💬 {c.author.name}: {c.message}")
                    count += 1
                time.sleep(1)
            print(f"📊 Received {count} messages during test.")
            return True
        else:
            print("❌ YouTube Chat connection FAILED to start.")
            return False
    except Exception as e:
        print(f"❌ YouTube error: {e}")
        return False

if __name__ == "__main__":
    print("=== VRTICS DIAGNOSTIC TOOL ===")
    s_ok = check_supabase()
    y_ok = check_youtube()
    
    print("\n=== FINAL VERDICT ===")
    if s_ok and y_ok:
        print("🚀 SYSTEM READY: Both Supabase and YouTube are working correctly.")
    else:
        print("⚠️ SYSTEM ISSUES: Check the errors above.")
