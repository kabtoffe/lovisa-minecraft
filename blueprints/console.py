# Runs on the server host: types lines from stdin into the Minecraft container's console.
# usage: console.py <container>
import socket, sys, time
s = socket.socket(socket.AF_UNIX); s.connect("/var/run/docker.sock")
s.sendall(("POST /containers/%s/attach?stream=1&stdin=1 HTTP/1.1\r\nHost: docker\r\nConnection: Upgrade\r\nUpgrade: tcp\r\n\r\n" % sys.argv[1]).encode())
print(s.recv(200).split(b"\r\n")[0].decode())
for line in sys.stdin.read().splitlines():
    s.sendall(line.encode() + b"\n"); time.sleep(0.02)
time.sleep(1); s.close()
