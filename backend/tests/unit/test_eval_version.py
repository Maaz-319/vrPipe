from versioning import eval_version


def test_eval_version_is_ten_hex_chars_and_stable() -> None:
    version = eval_version("tree-a", "tree-b", "commit-c")
    assert len(version) == 10
    assert int(version, 16) >= 0
    assert version == eval_version("tree-a", "tree-b", "commit-c")


def test_any_input_change_gives_a_new_version() -> None:
    base = eval_version("a", "b", "c")
    assert eval_version("x", "b", "c") != base
    assert eval_version("a", "x", "c") != base
    assert eval_version("a", "b", "x") != base


def test_inputs_cannot_shift_into_each_other() -> None:
    assert eval_version("ab", "c", "d") != eval_version("a", "bc", "d")
