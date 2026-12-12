import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gemini_helper
from gemini_helper import GeminiSecurityAssistant, EyeQualitySignal, rule_based_log_report


def fake_client(payload=None, error=None):
    def generate_content(**_kwargs):
        if error:
            raise error
        return SimpleNamespace(parsed=EyeQualitySignal(**payload), text='')
    return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))


GOOD = dict(quality_ok=True, blur_risk='low', eye_closed=False, screen_or_print_risk='low',
            reason='Ảnh rõ', confidence_note='heuristic')


class GeminiHelperTests(unittest.TestCase):
    def setUp(self):
        self.assistant = GeminiSecurityAssistant()
        self.image = np.full((64, 64, 3), 120, np.uint8)

    def test_gemini_cannot_overturn_a_local_rejection(self):
        self.assistant.client = fake_client(GOOD)
        with patch.object(self.assistant, 'local_optical_liveness_check',
                          return_value={'is_valid': False, 'reason': 'Màn hình', 'spoof_type': 'SCREEN'}):
            result = self.assistant.check_eye_liveness_and_quality(self.image)
        self.assertFalse(result['is_valid'])

    def test_gemini_high_screen_risk_asks_for_recapture(self):
        self.assistant.client = fake_client(dict(GOOD, screen_or_print_risk='high', reason='Thấy viền điện thoại'))
        with patch.object(self.assistant, 'local_optical_liveness_check', return_value={'is_valid': True}):
            result = self.assistant.check_eye_liveness_and_quality(self.image)
        self.assertFalse(result['is_valid'])
        self.assertEqual(result['spoof_type'], 'GEMINI_SPOOF_RISK')
        self.assertEqual(result['gemini']['screen_or_print_risk'], 'high')

    def test_gemini_failure_is_fail_safe_to_local_result(self):
        self.assistant.client = fake_client(error=TimeoutError('timeout'))
        with patch.object(gemini_helper.time, 'sleep'), \
             patch.object(self.assistant, 'local_optical_liveness_check', return_value={'is_valid': True}):
            result = self.assistant.check_eye_liveness_and_quality(self.image)
        self.assertTrue(result['is_valid'])
        self.assertFalse(result['gemini']['available'])

    def test_rule_based_report_counts_without_inventing_numbers(self):
        logs = [{'time': '2026-12-08 23:10:00', 'action': 'SPOOFING_ATTEMPT', 'claimed': 'NV#5'}] + \
               [{'time': '2026-12-08 10:00:00', 'action': 'ENTRY_DENIED', 'claimed': 'NV#7'}] * 3 + \
               [{'time': '2026-12-08 10:05:00', 'action': 'ENTRY_GRANTED', 'claimed': 'NV#1'}]
        report = rule_based_log_report(logs)
        self.assertEqual(report['risk_level'], 'Đáng ngờ')
        self.assertIn('5 bản ghi', report['summary'])
        self.assertTrue(any('NV#7: 3' in f for f in report['findings']))
        self.assertTrue(any('22h-6h' in f for f in report['findings']))

    def test_rule_based_report_flags_high_denial_rate(self):
        logs = [{'time': '2026-12-08 10:00:00', 'action': 'ENTRY_DENIED', 'matched': 'NV#1'}] * 7 + \
               [{'time': '2026-12-08 10:00:00', 'action': 'ENTRY_GRANTED', 'matched': 'NV#1'}] * 3 + \
               [{'time': '2026-12-08 10:00:00', 'action': 'ENTRY_GRANTED', 'method': 'PASSWORD'}] * 20
        report = rule_based_log_report(logs)
        self.assertEqual(report['risk_level'], 'Đáng ngờ')
        self.assertTrue(any('7/10' in f for f in report['findings']), report['findings'])

    def test_logs_without_client_use_rule_based_source(self):
        self.assistant.client = None
        result = self.assistant.analyze_security_logs([{'time': '2026-12-08 10:00:00', 'action': 'ENTRY_GRANTED'}])
        self.assertEqual(result['source'], 'rule_based')
        self.assertEqual(result['report']['risk_level'], 'Bình thường')


if __name__ == '__main__':
    unittest.main()
