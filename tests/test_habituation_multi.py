from houndmind_ai.behavior.habituation import HabituationModule


class DummyContext:
    def __init__(self):
        self.data = {}

    def set(self, key, value):
        self.data[key] = value

    def get(self, key, default=None):
        return self.data.get(key, default)


def test_habituation_multiple_stimuli_and_thresholds(monkeypatch):
    t = {"now": 0.0}
    monkeypatch.setattr("houndmind_ai.behavior.habituation.time.time", lambda: t["now"]) 

    ctx = DummyContext()
    # configure both sound and touch with different thresholds
    ctx.set(
        "settings",
        {
            "habituation": {
                "enabled": True,
                "stimuli": ["sound", "touch"],
                "window_s": 1.0,
                "threshold": 2,
                "recovery_s": 2.0,
            }
        },
    )
    module = HabituationModule("habituation")

    # Sound events: two quick events -> habituated
    ctx.set("perception", {"sound": True, "sound_valid": True, "touch": False, "touch_valid": True})
    module.tick(ctx)
    assert not ctx.get("habituation:sound:habituated")
    t["now"] += 0.3
    module.tick(ctx)
    assert ctx.get("habituation:sound:habituated") is True

    # Touch events should be independent and not yet habituated
    ctx.set("perception", {"sound": False, "sound_valid": True, "touch": True, "touch_valid": True})
    t["now"] += 0.1
    module.tick(ctx)
    assert not ctx.get("habituation:touch:habituated")

    # Second touch within window should habituate touch
    t["now"] += 0.2
    module.tick(ctx)
    assert ctx.get("habituation:touch:habituated") is True

    # Nothing else is published: the flag is the whole output. The LED request and the
    # `telemetry:` snapshot this module used to write had no reader (#78, #163).
    assert ctx.get("led_request:habituation:sound") is None
    assert ctx.get("telemetry:habituation:sound") is None
    assert ctx.get("led_request:habituation:touch") is None
    assert ctx.get("telemetry:habituation:touch") is None

    # Advance beyond recovery and ensure flags clear
    t["now"] += 3.0
    ctx.set("perception", {"sound": False, "sound_valid": True, "touch": False, "touch_valid": True})
    module.tick(ctx)
    assert ctx.get("habituation:sound:habituated") in (False, None)
    assert ctx.get("habituation:touch:habituated") in (False, None)
