import unittest


class BranchProtectionProbe(unittest.TestCase):
    def test_intentional_failure(self):
        self.fail('intentional branch protection test')
