"""The demo namespace sits INSIDE the real root (`renewvan/demo/...`), so every consumer of
`renewvan/#` receives it. It mirrors the real layout one level down (hub ADR 0039):
`renewvan/demo/entity/...` for the simulated van, `renewvan/demo/driver/...` for the simulated
fleet. These tests pin the properties that keep that safe, from the point of view of the
consumers that matter.
"""

from pathlib import Path

from driver_demo.controller import ENABLED_SET_TOPIC, ENABLED_TOPIC
from driver_demo.publisher import HEALTH_TOPIC
from driver_demo.scenario import (
    TOPIC_ROOT,
    fleet_messages_at,
    initial_messages,
    load_fleet,
    load_scenarios,
)

SCENARIO_DIR = Path(__file__).resolve().parent.parent / "scenarios"
SCENARIOS = load_scenarios(SCENARIO_DIR)
FLEET = load_fleet(SCENARIO_DIR)
SWITCH_TOPICS = [ENABLED_TOPIC, ENABLED_SET_TOPIC, HEALTH_TOPIC]


def entity_topics():
    for s in SCENARIOS:
        yield from initial_messages(s)


def driver_topics():
    start = fleet_messages_at(FLEET, 0)
    yield from start.info
    yield from start.health


def every_topic():
    yield from entity_topics()
    yield from driver_topics()
    yield from SWITCH_TOPICS


def test_everything_lives_under_renewvan_demo():
    assert TOPIC_ROOT == "renewvan/demo"
    assert all(t.startswith("renewvan/demo/") for t in every_topic())


def test_the_demo_switch_and_health_topics_are_unchanged():
    assert ENABLED_TOPIC == "renewvan/demo/enabled"
    assert ENABLED_SET_TOPIC == "renewvan/demo/enabled/set"
    assert HEALTH_TOPIC == "renewvan/demo/health"


def test_simulated_instances_mirror_the_real_entity_layout():
    """`renewvan/demo/entity/<entity>/<id>/<property>`: the real topic with `demo/` inserted."""
    for topic in entity_topics():
        parts = topic.split("/")
        assert parts[:3] == ["renewvan", "demo", "entity"] and len(parts) == 6, topic


def test_the_simulated_fleet_mirrors_the_real_driver_layout():
    """`renewvan/demo/driver/<key>/{info,health}`."""
    topics = list(driver_topics())
    assert topics
    for topic in topics:
        parts = topic.split("/")
        assert parts[:3] == ["renewvan", "demo", "driver"] and len(parts) == 5, topic
        assert parts[4] in {"info", "health"}, topic


def test_no_demo_topic_is_a_real_entity_or_driver_topic():
    """The logger writes only `renewvan/entity/...`; fleet consumers read `renewvan/driver/...`.
    The second segment of every demo topic is `demo`, so neither ever sees one."""
    for topic in every_topic():
        assert topic.split("/")[1] == "demo", topic


def test_scenario_ids_are_single_topic_segments():
    for s in SCENARIOS:
        assert "/" not in s.id and "#" not in s.id and "+" not in s.id
