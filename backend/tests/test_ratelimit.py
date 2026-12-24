from app.ratelimit import RateLimiter, key_part


class FakeMonotonic:
    def __init__(self) -> None:
        self.value = 1000.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


def limiter() -> tuple[RateLimiter, FakeMonotonic]:
    mono = FakeMonotonic()
    return RateLimiter(mono, max_keys=3), mono


def test_calls_under_the_limit_pass_and_the_next_is_refused() -> None:
    rl, _ = limiter()
    assert [rl.check_and_hit("k", 2, 60) for _ in range(2)] == [None, None]
    assert rl.check_and_hit("k", 2, 60) == 60


def test_retry_after_counts_down_and_the_window_slides() -> None:
    rl, mono = limiter()
    rl.check_and_hit("k", 1, 60)
    mono.advance(45)
    assert rl.check_and_hit("k", 1, 60) == 15
    mono.advance(15)
    assert rl.check_and_hit("k", 1, 60) is None


def test_keys_are_independent() -> None:
    rl, _ = limiter()
    rl.check_and_hit("a", 1, 60)
    assert rl.check_and_hit("b", 1, 60) is None


def test_retry_after_alone_does_not_record_a_hit() -> None:
    rl, _ = limiter()
    for _ in range(5):
        assert rl.retry_after("k", 1, 60) is None


def test_clear_forgets_a_key() -> None:
    rl, _ = limiter()
    rl.hit("k", 60)
    assert rl.retry_after("k", 1, 60) is not None
    rl.clear("k")
    assert rl.retry_after("k", 1, 60) is None


def test_memory_stays_bounded_when_many_distinct_keys_arrive() -> None:
    rl, _ = limiter()
    for i in range(50):
        rl.hit(f"k{i}", 60)
    assert len(rl._events) <= 3  # noqa: SLF001


def test_expired_keys_are_swept_before_live_ones_are_dropped() -> None:
    rl, mono = limiter()
    rl.hit("old1", 10)
    rl.hit("old2", 10)
    mono.advance(11)
    rl.hit("live", 60)
    rl.hit("new", 60)
    assert rl.retry_after("live", 1, 60) is not None
    assert rl.retry_after("new", 1, 60) is not None


def test_key_part_hides_the_value_and_is_stable() -> None:
    assert key_part("priya@example.com") == key_part("priya@example.com")
    assert "priya" not in key_part("priya@example.com")
