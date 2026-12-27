import unittest
from types import SimpleNamespace

from src.task.toa_results import ToAOutcome, ToAResult, decide_retry, parse_crest_count, result_text_candidates


class TestToACrestRecognition(unittest.TestCase):
    def test_labelled_counts_and_complete_star_rows(self):
        for items, expected in [
            (['Crests Earned: 0/3'], 0),
            (['1 Crest'], 1),
            (['Stars: 2/3'], 2),
            (['Crests Obtained: 3'], 3),
            (['获得星数：２／３'], 2),
            (['獲得印記：3/3'], 3),
            (['★★☆'], 2),
            (['Stars: ★ ★ ★'], 3),
            (['☆☆☆'], 0),
        ]:
            with self.subTest(items=items):
                self.assertEqual(parse_crest_count(items), expected)

    def test_split_label_and_value_join_only_on_nearby_same_row(self):
        def box(text, x, y, width):
            return SimpleNamespace(name=text, x=x, y=y, width=width, height=20)
        label = box('Crests Earned:', 10, 20, 130)
        for value, expected in [(box('2/3', 150, 20, 30), 2),
                                (box('2/3', 150, 55, 30), None),
                                (box('2/3', 400, 20, 30), None)]:
            self.assertEqual(parse_crest_count(result_text_candidates([label, value])), expected)

    def test_unlabelled_or_out_of_range_counts_are_unknown(self):
        for items in [
            [], ['3/3'], ['12/12'], ['Crests Earned: 4/3'],
            ['Crests: 12/12'], ['12:03'], ['3 crests required to unlock'],
            ['★★'], ['Clear the challenge with at least 150s remaining'],
            ['Crests: 1/3', 'Crests: 3/3'], ['Stars: 3/3', '★★☆'],
        ]:
            with self.subTest(items=items):
                self.assertIsNone(parse_crest_count(items))

    def test_unique_objective_rows_with_explicit_status(self):
        for items, expected in [
            (['✓ Clear the challenge', '✓ Clear the challenge with at least 90s left',
              '✗ Clear the challenge with at least 150s left'], 2),
            (['Clear the challenge Completed', 'Clear the challenge with at least 90s left Not Completed',
              'Clear the challenge with at least 150s left Not Completed'], 1),
            (['已完成 完成挑战', '已完成 挑战剩余时间不少于90秒', '已完成 挑战剩余时间不少于150秒'], 3),
        ]:
            with self.subTest(items=items):
                self.assertEqual(parse_crest_count(items), expected)

    def test_partial_duplicate_and_inconsistent_rows_are_not_scores(self):
        for items in [
            ['✓ Clear the challenge', '✓ Clear the challenge with at least 90s left'],
            ['✓ Clear the challenge', '✓ Clear the challenge', '✓ Clear the challenge'],
            ['✓ Clear the challenge', '✗ Clear the challenge', '✓ Clear the challenge with at least 90s left',
             '✓ Clear the challenge with at least 150s left'],
            ['✓ Clear the challenge', '✗ Clear the challenge with at least 90s left',
             '✓ Clear the challenge with at least 150s left'],
            ['✗ Clear the challenge', '✓ Clear the challenge with at least 90s left',
             '✓ Clear the challenge with at least 150s left'],
        ]:
            with self.subTest(items=items):
                self.assertIsNone(parse_crest_count(items))

    def test_explicit_result_time_compared_to_displayed_objectives(self):
        # Different floors can have different requirements. Never hard-code
        # 90/150s, nor infer a final time from the last active combat frame.
        base = ['Clear the challenge', 'Clear the challenge with at least 120s remaining',
                'Clear the challenge with at least 180s remaining']
        for result_time, expected in [
            ('Remaining Time: 01:59', 1),
            ('Remaining Time: 02:00', 2),
            ('Time Left: 180s', 3),
            ('Time Remaining: 03:00:01', 3),
            ('02:00', None),
            ('Remaining Time: 00:65', None),
        ]:
            with self.subTest(time=result_time):
                self.assertEqual(parse_crest_count([*base, result_time]), expected)
        self.assertIsNone(parse_crest_count(['Remaining Time: 04:59']))
        self.assertIsNone(parse_crest_count([*base, 'Remaining Time: 03:00', 'Stars: 2/3']))

    def test_hazard_three_timed_objectives_without_basic_clear(self):
        goals = [f'Clear the challenge with at least {seconds}s left' for seconds in (90, 150, 180)]
        self.assertIsNone(parse_crest_count(goals))
        for time, expected in [('01:29', 0), ('01:30', 1), ('02:30', 2), ('03:00', 3)]:
            self.assertEqual(parse_crest_count([*goals, f'Remaining Time: {time}']), expected)
        for count in range(4):
            marked = [f'{"✓" if i < count else "✗"} {goal}' for i, goal in enumerate(goals)]
            self.assertEqual(parse_crest_count(marked), count)
        self.assertIsNone(parse_crest_count([f'✗ {goals[0]}', f'✓ {goals[1]}', f'✗ {goals[2]}']))
        self.assertIsNone(parse_crest_count([*goals[:2], 'Remaining Time: 03:00']))
        self.assertIsNone(parse_crest_count([*goals, 'Remaining Time: 03:00', 'Stars: 2/3']))

    def test_partial_status_conflicting_with_explicit_final_time_is_unknown(self):
        items = ['✓ Clear the challenge', '✗ Clear the challenge with at least 120s remaining',
                 'Clear the challenge with at least 180s remaining', 'Remaining Time: 03:00']
        self.assertIsNone(parse_crest_count(items))


class TestToARetryPolicy(unittest.TestCase):
    def decision(self, result, **overrides):
        settings = dict(retries_used=0, max_retries=3, target_stars=3,
                        retry_failed=True, stop_on_target=True, retry_below_target=False)
        settings.update(overrides)
        return decide_retry(result, **settings)

    def test_default_retries_failure_and_timeout_only_with_button(self):
        for outcome in (ToAOutcome.DEFEAT, ToAOutcome.TIMEOUT):
            with self.subTest(outcome=outcome):
                self.assertTrue(self.decision(ToAResult(outcome, retry_available=True)).retry)
                self.assertFalse(self.decision(ToAResult(outcome)).retry)
                self.assertFalse(self.decision(ToAResult(outcome, retry_available=True), retry_failed=False).retry)

    def test_default_stops_on_clear_at_or_below_target(self):
        for stars in (0, 1, 2, 3, None):
            with self.subTest(stars=stars):
                self.assertFalse(self.decision(ToAResult(ToAOutcome.SUCCESS, stars, True)).retry)

    def test_opt_in_below_target_retries_verified_count_only(self):
        for stars, expected in [(0, True), (1, True), (2, True), (3, False), (None, False)]:
            with self.subTest(stars=stars):
                self.assertEqual(self.decision(ToAResult(ToAOutcome.SUCCESS, stars, True),
                                               retry_below_target=True).retry, expected)

    def test_target_zero_means_any_clear_even_without_readable_stars(self):
        result = ToAResult(ToAOutcome.SUCCESS, retry_available=True)
        self.assertEqual(self.decision(result, target_stars=0).reason, 'target achieved')
        self.assertTrue(self.decision(result, target_stars=0, stop_on_target=False).retry)

    def test_disabling_target_stopping_allows_target_clears_within_budget(self):
        clear = ToAResult(ToAOutcome.SUCCESS, 3, True)
        self.assertTrue(self.decision(clear, stop_on_target=False).retry)
        self.assertFalse(self.decision(clear, stop_on_target=False, retries_used=3).retry)
        self.assertFalse(self.decision(ToAResult(ToAOutcome.SUCCESS, 3), stop_on_target=False).retry)

    def test_unknown_result_or_count_never_triggers_retry(self):
        self.assertFalse(self.decision(ToAResult(retry_available=True), stop_on_target=False).retry)
        for score in (None, -1, 4, True, '3'):
            self.assertFalse(self.decision(ToAResult(ToAOutcome.SUCCESS, score, True),
                                           retry_below_target=True, stop_on_target=False).retry)

    def test_retry_budget_counts_additional_attempts(self):
        fail = ToAResult(ToAOutcome.DEFEAT, retry_available=True)
        for used in range(4):
            self.assertEqual(self.decision(fail, retries_used=used).retry, used < 3)
        self.assertFalse(self.decision(fail, max_retries=0).retry)


if __name__ == '__main__':
    unittest.main()
