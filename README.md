# driver-demo

A simulated van on the Renewvan bus, so the dashboard (and any other consumer) can be
developed and shown without a van, a Pi, or hardware. It replays the scenarios in
[`scenarios/`](scenarios/) on a shared 1 Hz clock under a **separate topic root**,
`renewvan/demo/`, so demo values never overwrite retained real state (`renewvan/entity/...`) and
never reach the logger / InfluxDB (it only writes `renewvan/entity/...`). Under `demo/` it mirrors
the real layout one level down (hub ADR 0039): `renewvan/demo/entity/...` and
`renewvan/demo/driver/...`. It also publishes a simulated **Driver fleet** (each Driver's
info and health) so the dashboard's Driver page has something to show. driver-demo is the
simulator, **not a Driver** in the Renewvan glossary sense: it has no manifest or info of its own,
and the repo keeps its `driver-demo` artifact name only for historical reasons.

Inspired by Venus OS's Demo mode: `dbus-recorder`'s `play.py` replays recordings of real
services under the same D-Bus service names the real hardware uses, loops them, and resets to
the recording's initial state at the end of each loop. `driver-demo` does the same on MQTT: the
same entities and property names as the real bus, a looping timeline per entity, and a full
reset to the initial record at each loop restart.

## Topic contract

Authoritative: [`hub/docs/demo-mode.md`](../hub/docs/demo-mode.md).

| Topic | Direction | Payload |
|---|---|---|
| `renewvan/demo/enabled/set` | client → driver-demo | JSON `true` / `false`, not retained: the command |
| `renewvan/demo/enabled` | driver-demo → bus | JSON `true` / `false`, retained: the shared state every client follows |
| `renewvan/demo/entity/<entity>/<id>/<property>` | driver-demo → bus | `json.dumps(value)`, retained, QoS 1 (identical encoding to `renewvan/entity/...`), only while on. Every key of a scenario's `initial` record goes out generically, so the identity fields `driver` (the owning Driver's key) and `name` are published like any other property |
| `renewvan/demo/health` | driver-demo → bus | bare `online` / `offline` (LWT), retained: driver-demo's own last-will topic |
| `renewvan/demo/driver/<driver>/info` | driver-demo → bus | Driver info JSON from the fleet file, retained, only while on; absent for a Driver declared with no info |
| `renewvan/demo/driver/<driver>/health` | driver-demo → bus | bare `online` / `offline` per the fleet file, retained, only while on (includes `renewvan/demo/driver/router/health`) |

driver-demo always runs and is **idle until switched on**: one MQTT connection and a 1 Hz tick that
publishes nothing. Any client turns the demo on or off for everyone by publishing the command.

- **Enabled:** every property of every scenario's `initial` record is published, then at `t`
  seconds into the loop only the properties of the timeline step at `t`. The fleet's info and
  health are published at loop start; the flapping Driver's health then follows its
  `health_timeline` and resets at each loop restart. Every scenario and the fleet restart at their
  beginning each time the demo is switched on; a repeated `true` does not restart it.
- **Disabled:** every simulated topic, including every simulated Driver's info and health, is
  cleared (empty retained payload, the ADR 0008 "no value" convention) and `enabled` is
  republished as `false`.
- **Boot:** a retained `enabled: true` resumes the demo from the initial state; no retained
  value means off.
- **`SIGTERM`/`SIGINT`:** the van is cleared and the broker's acknowledgements awaited, then
  `renewvan/demo/health` is set to `offline`. `enabled` is left as it was, so a Pi that reboots
  in demo mode comes back in demo mode.
- Anything but a JSON boolean on `enabled/set` is ignored and logged.
- Entity command topics (`.../set`) are not simulated; demo state is read-only.
- It uses a clean MQTT session: all state is in retained topics, and a persistent session would
  replay a `/set` queued while driver-demo was down.

`/set` runs on paho's network thread, which also receives the broker's acknowledgements, so it
only queues the request and the 1 Hz driver thread applies it (waiting for acks on the network
thread deadlocks until the timeout and nothing is cleared).

## Scenarios and fleet

Owned by the hub repo (`hub/schema/demo/`, the source of truth, validated by
`hub/schema/validate-demo.py`). `scenarios/` here is a committed copy so CI and `docker build`
are self-contained. Refresh it after changing the hub files:

```bash
scripts/sync-scenarios.sh   # copies ../hub/schema/demo/*.demo.json and *.demo-fleet.json
```

The fleet is one separate file, `scenarios/fleet.demo-fleet.json` (`drivers[]`, each entry keyed
by `driver`), read by its own loader (`load_fleet`); the entity loader's `*.demo.json` glob never
matches it. The script copies every `*.demo.json`, so a new scenario file (for example the
second battery, `battery.wattcycle.demo.json`) needs no script, Dockerfile, or loader change.

`tests/test_scenarios_in_sync.py` fails when `../hub` is present and the copy has drifted.

## Configuration

| Variable | Default | Notes |
|---|---|---|
| `MQTT_HOST` | `mosquitto` | Renewvan bus broker |
| `MQTT_PORT` | `1883` | |
| `MQTT_USERNAME` | _(none)_ | |
| `MQTT_PASSWORD` | _(none)_ | |
| `DEMO_SCENARIO_DIR` | `/app/scenarios` | directory of `*.demo.json` and the one `*.demo-fleet.json` (baked into the image) |

## Running

```bash
pip install -r requirements.txt
MQTT_HOST=localhost DEMO_SCENARIO_DIR=./scenarios python -m driver_demo.main
```

```bash
docker build -t driver-demo .
docker run --rm --network host -e MQTT_HOST=localhost driver-demo
```

Switch it on and watch it:

```bash
mosquitto_pub -t renewvan/demo/enabled/set -m true
mosquitto_sub -t 'renewvan/demo/#' -v
```

## Testing

```bash
pip install -r requirements.txt -r requirements-test.txt
pytest tests/ -v
```

No broker needed: `scenario.py` and `controller.py` are pure and the driver is tested with a fake
controller and clock. The unit tests cannot see broker behaviour though (a fake publisher hid a
deadlock on the MQTT thread), so after changing the controller or publisher, run it against a
real mosquitto: toggle `enabled/set` from a second client, then confirm with
`mosquitto_sub -t 'renewvan/demo/#' --retained-only` that the van and the fleet are gone after
`false`.

## Releasing

Start a release from **Actions → Release → Run workflow**, or
`gh workflow run release.yml -f bump=minor` (`patch`, `major`, or `-f version=0.2.0`
to set it explicitly). One run works out the next version from the latest `v*` tag,
tags `main`, creates the GitHub release and builds and publishes
`ghcr.io/<owner>/driver-demo:<tag>` (and `:latest`), which `hub`'s deployment compose
file pins by tag (never builds from source — see
`hub/docs/adr/0001-compose-services-via-pinned-images-not-git-submodules.md`).

A beta from a feature branch: dispatch the workflow on that branch with **prerelease**
ticked. It runs the tests, publishes only its own tag (never `:latest`) and writes nothing
to `main`. The process is shared by every Renewvan repo and lives in `hub` (`hub/docs/adr/0015-one-release-process-via-reusable-workflows.md`);
this repo's `release.yml` only says what it ships.
