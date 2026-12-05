from app.parsing import message_text, parse_verdict


def test_parse_json_booleans():
    assert parse_verdict('{"nsfw": false}') is False
    assert parse_verdict('{"nsfw": true}') is True


def test_parse_string_booleans_and_fences():
    assert parse_verdict('```json\n{"nsfw": "false"}\n```') is False
    assert parse_verdict('{"nsfw": "true"}') is True


def test_any_true_wins_when_objects_disagree():
    text = '{"nsfw": false}\n{"nsfw": true}'
    assert parse_verdict(text) is True


def test_case_insensitive_key():
    assert parse_verdict('{"NSFW": false}') is False


def test_unusable_text_is_none():
    assert parse_verdict("") is None
    assert parse_verdict("the image looks fine") is None
    assert parse_verdict("maybe") is None


def test_bare_boolean():
    assert parse_verdict("false") is False
    assert parse_verdict("true") is True


def test_message_text_flattens_parts():
    content = [
        {"type": "text", "text": '{"nsfw": false}'},
        " ignored",
    ]
    assert parse_verdict(message_text(content)) is False
