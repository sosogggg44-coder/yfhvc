"""
🛡️ VRTICS Fortress Guard
الوظيفة: مراقبة سكريبت daemon.py وإعادة تشغيله فوراً في حال توقفه.
"""
import subprocess
import time
import os
import sys

# المسار إلى السكريبت الأساسي
DAEMON_SCRIPT = "daemon.py"

def log(msg):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] [GUARD] {msg}")

def run_daemon():
    while True:
        log(f"🚀 Starting {DAEMON_SCRIPT}...")
        try:
            # تشغيل السكريبت وانتظار خروجه
            process = subprocess.Popen([sys.executable, DAEMON_SCRIPT])
            process.wait()
            
            if process.returncode != 0:
                log(f"⚠️ {DAEMON_SCRIPT} crashed with exit code {process.returncode}.")
            else:
                log(f"ℹ️ {DAEMON_SCRIPT} exited normally.")
        except Exception as e:
            log(f"❌ Error running daemon: {e}")
        
        log("⏳ Restarting in 5 seconds...")
        time.sleep(5)

if __name__ == "__main__":
    if not os.path.exists(DAEMON_SCRIPT):
        print(f"Error: {DAEMON_SCRIPT} not found!")
        sys.exit(1)
    
    try:
        run_daemon()
    except KeyboardInterrupt:
        log("🛑 Guard stopped by user.")
