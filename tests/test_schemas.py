import json

import pytest

from ai.schemas import (
    ModelResponseError,
    clean_labels,
    normalize_box,
    parse_model_response,
    response_schema,
)


def reply(**changes):
    data = {
        "description": "Cup moved",
        "has_error": True,
        "category": "Prop",
        "severity": "Critical",
        "recommended_fix": "Move it back",
        "box_2d": [100, 200, 300, 400],
    }
    return json.dumps(data | changes)


def test_valid_reply():
    issue = parse_model_response(reply())
    assert (issue.category, issue.severity, issue.box_2d) == ("Prop", "Critical", [100, 200, 300, 400])
    assert issue.warnings == []


def test_case_and_code_fences_are_accepted():
    issue = parse_model_response(f"```json\n{reply(category='prop', severity='MINOR')}\n```", ["Prop"])
    assert (issue.category, issue.severity, issue.warnings) == ("Prop", "Minor", [])


def test_unknown_values_are_normalised_with_warnings():
    issue = parse_model_response(reply(category="movement", severity="high"), ["Prop"])
    assert (issue.category, issue.severity) == ("Other", "Minor")
    assert len(issue.warnings) == 2


def test_x_first_boxes_are_converted():
    assert normalize_box([792, 553, 837, 817], x_first=True) == ([553, 792, 817, 837], None)


def test_open_search_accepts_any_label():
    assert parse_model_response(reply(category="car door.")).category == "Car door"
    vague = parse_model_response(reply(category="continuity error"))
    assert vague.category == "Other" and vague.warnings


def test_change_outside_the_focus_is_not_reported():
    assert parse_model_response(reply(category="Other"), ["Hat"]).has_error is False


def test_schema_limits_categories_only_with_a_focus():
    assert "enum" not in response_schema()["properties"]["category"]
    assert response_schema(["Hat"])["properties"]["category"]["enum"] == ["Hat", "Other", "None"]


def test_labels_are_cleaned_and_unique():
    assert clean_labels([" red mug ", "Red Mug", "", None, "none", "x" * 50]) == ["Red mug", "X" + "x" * 29]


def test_pixel_boxes_are_scaled():
    box, _ = normalize_box([320, 90, 640, 180], x_first=True, pixel_size=(640, 360))
    assert box == [250, 500, 500, 1000]


def test_no_error_ignores_other_fields():
    assert parse_model_response('{"has_error": false, "category": "None"}').has_error is False


@pytest.mark.parametrize("raw", ["", "not json", "[]", "{}", '{"has_error": "yes"}', reply(description=" ")])
def test_unusable_replies_are_rejected(raw):
    with pytest.raises(ModelResponseError):
        parse_model_response(raw)


@pytest.mark.parametrize(
    "value, expected, warned",
    [
        (None, None, False),
        ([], None, False),
        ([-20, 0, 500, 1200], [0, 0, 500, 1000], True),
        ([500, 0, 100, 100], None, True),
        ([1, 2, 3], None, True),
        (["a", 0, 1, 2], None, True),
        ([0, 0, float("nan"), 5], None, True),
        ([0, 0, float("inf"), 5], None, True),
    ],
)
def test_boxes(value, expected, warned):
    box, warning = normalize_box(value)
    assert box == expected
    assert bool(warning) is warned


def test_reply_length_is_bounded():
    fields = response_schema()["properties"]
    assert all("maxLength" in fields[name] for name in ("description", "category", "recommended_fix"))
    box = next(option for option in fields["box_2d"]["anyOf"] if option["type"] == "array")
    assert (box["minItems"], box["maxItems"]) == (4, 4)
