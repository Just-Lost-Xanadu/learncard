from app.services.srs import next_state


def test_forgot_resets_interval():
    ease, interval, reps, lapses = next_state(2.5, 10, 3, 0, 0)
    assert interval == 1
    assert reps == 0
    assert lapses == 1
    assert ease < 2.5


def test_first_success_is_one_day():
    _, interval, reps, _ = next_state(2.5, 0, 0, 0, 4)
    assert interval == 1
    assert reps == 1


def test_second_success_is_three_days():
    _, interval, reps, _ = next_state(2.5, 1, 1, 0, 4)
    assert interval == 3
    assert reps == 2


def test_later_success_multiplies_by_ease():
    ease, interval, reps, _ = next_state(2.5, 3, 2, 0, 4)
    assert interval == round(3 * 2.5)
    assert reps == 3
    assert 1.3 <= ease <= 2.8


def test_easy_rating_raises_ease():
    ease_before = 2.5
    ease, _, _, _ = next_state(ease_before, 5, 2, 0, 5)
    assert ease > ease_before


def test_hard_rating_lowers_ease():
    ease, _, _, _ = next_state(2.5, 5, 2, 0, 3)
    assert ease < 2.5


def test_ease_bounds():
    ease, _, _, _ = next_state(1.31, 1, 1, 0, 0)
    assert ease >= 1.3
    ease2, _, _, _ = next_state(2.79, 5, 3, 0, 5)
    assert ease2 <= 2.8
