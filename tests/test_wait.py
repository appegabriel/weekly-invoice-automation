from datetime import datetime
from zoneinfo import ZoneInfo

from invoicer.wait import MAX_SLICE, main, seconds_left

SYD = ZoneInfo("Australia/Sydney")
SUNDAY_0023 = datetime(2026, 11, 29, 0, 23, tzinfo=SYD)


def test_absolute_send_time():
    # Sunday 00:23 -> Monday 07:00 Sydney = 30 h 37 min.
    assert seconds_left("2026-11-30 07:00", SUNDAY_0023) == (30 * 60 + 37) * 60


def test_time_only_means_today_and_past_means_now():
    friday_0217 = datetime(2026, 12, 4, 2, 17, tzinfo=SYD)
    assert seconds_left("07:00", friday_0217) == (4 * 60 + 43) * 60
    assert seconds_left("07:00", datetime(2026, 12, 4, 9, 0, tzinfo=SYD)) == 0


def test_each_slice_sleeps_at_most_max():
    slept = []
    assert main(["--at", "2026-11-30 07:00", "--slices", "6"], sleep=slept.append, now=SUNDAY_0023) == 0
    assert slept == [MAX_SLICE]


def test_too_far_away_fails_instead_of_sending_early():
    slept = []
    assert main(["--at", "2026-12-02 07:00", "--slices", "6"], sleep=slept.append, now=SUNDAY_0023) == 1
    assert slept == []


def test_final_guard_refuses_to_send_early():
    assert main(["--at", "2026-11-30 07:00", "--slices", "0"], now=SUNDAY_0023) == 1
    on_time = datetime(2026, 11, 30, 7, 0, 30, tzinfo=SYD)
    assert main(["--at", "2026-11-30 07:00", "--slices", "0"], now=on_time) == 0


def test_no_send_time_means_no_wait():
    slept = []
    assert main(["--at", ""], sleep=slept.append) == 0
    assert slept == []
