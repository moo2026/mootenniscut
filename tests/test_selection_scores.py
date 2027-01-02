import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from selection_scores import score


def rows():
    return [dict(match=m, take=str(i), origin="user", keep=i >= 5, features={"n": i})
            for m in ('a', 'b') for i in range(10)]


class SelectionTest(unittest.TestCase):
    def test_no_leakage(self):
        data = rows()
        expected = score(data)
        for row in data[:10]:
            row["keep"] = not row["keep"]
        data.append(dict(match="a", take="10", origin="automatic", keep=True, features={"n": 20}))
        actual = score(data)
        self.assertEqual(actual["labelled"], 20)
        self.assertEqual(sum(actual["totals"].values()), 20)
        self.assertNotIn("holdout", actual["scores"][10])
        self.assertEqual([r["score"] for r in expected["scores"][:10]],
                         [r["score"] for r in actual["scores"][:10]])

    def test_reject(self):
        for extra in (rows()[0], dict(rows()[0], take="x", origin="unknown"),
                      dict(rows()[0], take="x", keep="false"),
                      dict(rows()[0], take="x", features={"n": float('nan')})):
            with self.assertRaises(ValueError):
                score(rows() + [extra])
        with self.assertRaises(ValueError):
            score(rows()[:10])


if __name__ == '__main__':
    unittest.main()
