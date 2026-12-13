"""Host tests for bwm.actions.Broker: plain asserts, stdlib only, run directly."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bwm import actions


def test_directional_plus_ok_keyboard():
    b = actions.Broker()
    assert b.key("up") == ["up"]
    assert b.key("s") == ["down"]
    assert b.key("l") == ["right"]
    assert b.key("return") == ["ok"]
    assert b.key("space") == ["ok"]
    assert b.key("escape") == ["back"]
    assert b.key("backspace") == ["back"]
    assert b.key("z") == []  # raw keys do not leak into scheme apps


def test_directional_without_ok_drops_ok():
    b = actions.Broker("directional")
    assert b.key("return") == []
    assert b.key("left") == ["left"]
    assert b.key("escape") == ["back"]


def test_selector_mapping():
    b = actions.Broker("selector")
    assert b.key("return") == ["ok"]
    assert b.key("space") == ["alt"]
    assert b.key("backspace") == ["alt"]
    assert b.key("escape") == ["back"]
    assert b.key("up") == []  # directions are not delivered to a selector
    assert b.mouse(0, 0, 1) == ["ok"]
    assert b.touch("swipe_left") == []


def test_mouse_velocity_steps_and_carry():
    b = actions.Broker()
    assert b.mouse(2, 0, 0) == []
    assert b.mouse(1, 0, 0) == ["right"]
    assert b.mouse(1, 0, 0) == []  # 1 unit left in carry
    assert b.mouse(0, -3, 0) == ["up"]
    assert b.mouse(0, 3, 0) == ["down"]
    assert b.mouse(0, 0, 1) == ["ok"]
    assert b.mouse(0, 0, 9) == ["ok"] * actions.Broker.CLICK_CAP


def test_mouse_flick_capped():
    b = actions.Broker()
    assert b.mouse(14, 0, 0) == ["right"] * 4
    big = b.mouse(100, -100, 0)
    assert big == ["right"] * actions.Broker.CAP + ["up"] * actions.Broker.CAP


def test_raw_passthrough_schemes():
    b = actions.Broker("keyboard")
    assert b.key("a") == ["a"]
    assert b.key("return") == ["return"]
    b = actions.Broker("full")
    assert b.key("a") == ["a"]
    assert b.mouse(3, 4, 1) == [("mouse", 3, 4, 1)]
    assert b.touch("tap") == ["tap"]
    b = actions.Broker("mouse")
    assert b.mouse(1, 2, 0) == [("mouse", 1, 2, 0)]
    assert b.key("a") == []
    b = actions.Broker("touch")
    assert b.touch("swipe_left") == ["swipe_left"]
    assert b.key("a") == []


def test_none_scheme_delivers_nothing():
    b = actions.Broker("none")
    assert b.key("return") == []
    assert b.mouse(9, 9, 3) == []
    assert b.touch("tap") == []


def test_touch_mapping():
    b = actions.Broker()
    assert b.touch("tap") == ["ok"]
    assert b.touch("swipe_up") == ["up"]
    assert b.touch("swipe_left") == ["left"]
    assert b.touch("two_finger_tap") == ["back"]
    b2 = actions.Broker("selector")
    assert b2.touch("tap") == ["ok"]
    assert b2.touch("two_finger_tap") == ["back"]


def test_precise_touch_mapping():
    b = actions.Broker("directional+precise")
    # a tap fires OK and carries its position for position-aware apps
    assert b.touch("tap", 20, 90) == ["ok", ("tap", 20, 90)]
    # swipes are not accepted in precise schemes
    assert b.touch("swipe_left") == []
    assert b.touch("swipe_up") == []
    assert b.touch("two_finger_tap") == ["back"]
    # keys still steer: directional mapping stays active
    assert b.key("a") == ["left"]
    assert b.key("return") == ["ok"]


def test_touch_first_scheme_hit_tests_taps():
    b = actions.Broker("directional+touch")
    assert b.touch("tap", 20, 90) == [("tap", 20, 90)]
    assert b.touch("tap") == []
    assert b.touch("swipe_up") == ["up"]
    assert b.touch("swipe_left") == ["left"]
    assert b.touch("two_finger_tap") == ["back"]
    assert b.key("a") == ["left"]
    assert b.key("return") == ["ok"]


def test_page_keys_map_in_directional_schemes():
    b = actions.Broker("directional+ok")
    assert b.key("q") == ["pgup"]
    assert b.key("e") == ["pgdn"]
    b2 = actions.Broker("selector")
    assert b2.key("q") == []  # not a directional context
    assert b2.key("e") == []


def test_check_validates():
    assert actions.check("Directional + OK ") == "directional+ok"
    try:
        actions.check("nonsense")
        assert False, "must reject"
    except actions.SchemeError:
        pass


def main():
    tests = [
        test_directional_plus_ok_keyboard,
        test_directional_without_ok_drops_ok,
        test_selector_mapping,
        test_mouse_velocity_steps_and_carry,
        test_mouse_flick_capped,
        test_raw_passthrough_schemes,
        test_none_scheme_delivers_nothing,
        test_touch_mapping,
        test_precise_touch_mapping,
        test_touch_first_scheme_hit_tests_taps,
        test_page_keys_map_in_directional_schemes,
        test_check_validates,
    ]
    failed = 0
    for t in tests:
        try:
            t()
        except Exception as exc:
            failed += 1
            print("FAIL %s [%s]: %s" % (t.__name__, type(exc).__name__, exc))
        else:
            print("PASS %s" % t.__name__)
    print("%d/%d passed" % (len(tests) - failed, len(tests)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
