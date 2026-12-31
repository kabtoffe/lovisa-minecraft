# Build queue

Push a blueprint and forget about it: a small worker next to the Minecraft Bedrock server builds
queued blueprints one at a time, finds the ground, places the blocks and checks a sample of them.

## Install (on the Docker host running the server)

    mkdir -p ~/minecraft-builder/queue/{inbox,working,done,failed}
    cp worker.py compose.yaml ~/minecraft-builder/
    cd ~/minecraft-builder
    printf 'DOCKER_GID=%s\nBUILD_UID=%s\nBUILD_GID=%s\n' "$(getent group docker | cut -d: -f3)" "$(id -u)" "$(id -g)" > .env
    docker compose up -d

The server container must be called `minecraft` (or set `MC_CONTAINER`) and have stdin and a TTY open.

## Use

    export BUILD_HOST=myserver          # SSH name of the Docker host
    python3 push.py house.json
    python3 push.py status
    ssh $BUILD_HOST docker compose -f minecraft-builder/compose.yaml logs --tail 20

Finished jobs end up in `queue/done/`, others in `queue/failed/`, each with a `.result.json`.
A job that was built but has mismatching blocks is in `done/` with `"ok": false`.

## Blueprint format

    {"version": 1, "every": 5,
     "parts": [{"ground": {"probes": [[x, z], ...], "lo": -52, "hi": 8},   // or {"y": -36}
                "blocks": [[x, dy, z, "stone"], ...],                      // dy counts from the ground
                "clear":  [[x, z, dy], ...]}]}                             // air above ground+dy, 35 blocks

(Comments are for explanation only; the file is plain JSON.)

## Safety

The worker needs the Docker socket, which is effectively root on the host. It runs without network
access and as an ordinary user, takes block data only, and can send the server nothing but
`tickingarea`, `fill` and `testforblock`. Anyone who can write to the inbox can overwrite your world,
so keep a backup.
