# -*- coding: utf-8 -*-
"""화면 (index.html) 이 call("이름") 으로 부르는 API 가 모두 sfm_app.Api 의 메서드인지 (2026-12-10: 함수를 클래스 한가운데 넣어
뒤 메서드 14 개가 클래스 밖으로 밀린 사고 재발 방지)."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import sfm_app  # noqa: E402


class ApiNamesTest(unittest.TestCase):
    def test_all_calls_exist(self):
        with open(os.path.join(HERE, "..", "bin", "ui", "index.html"), encoding="utf-8") as f:
            src = f.read()
        names = sorted(set(re.findall(r'call\(\s*"([a-z_0-9]+)"', src)))
        self.assertGreater(len(names), 30)
        missing = [n for n in names if not callable(getattr(sfm_app.Api, n, None))]
        self.assertEqual(missing, [])

    def test_no_nested_methods(self):
        import inspect
        for name, fn in inspect.getmembers(sfm_app, inspect.isfunction):
            self.assertNotIn("self", list(inspect.signature(fn).parameters)[:1], name)


if __name__ == "__main__":
    unittest.main()
