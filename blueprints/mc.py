"""Run console commands on the Minecraft server and return the log output.

MC_SSH        ssh target of the Docker host; leave unset if the server runs on this machine
MC_CONTAINER  container name (default: minecraft)
"""
import os, subprocess, time

HOST = os.environ.get("MC_SSH")
CONTAINER = os.environ.get("MC_CONTAINER", "minecraft")
CONSOLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "console.py")

def sh(command, stdin=None):
    argv = ["ssh", HOST, command] if HOST else ["sh", "-c", command]
    return subprocess.run(argv, input=stdin, capture_output=True, text=True, check=True).stdout

def run(commands, pause=3):
    start = sh("date -u +%Y-%m-%dT%H:%M:%SZ").strip()
    sh("cat > /tmp/lovisa-console.py", open(CONSOLE).read())
    sh(f"python3 /tmp/lovisa-console.py {CONTAINER}", "".join(c + "\n" for c in commands))
    time.sleep(max(pause, len(commands) * 0.055 + 5))  # one command per tick
    return sh(f"docker logs --since {start} {CONTAINER} 2>&1")
