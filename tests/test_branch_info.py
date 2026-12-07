import os
import tempfile
import unittest

import branch_info


class TestBranchInfo(unittest.TestCase):
    def test_regular_git_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, ".git"))
            with open(os.path.join(tmp, ".git", "HEAD"), "w", encoding="utf-8") as f:
                f.write("ref: refs/heads/dev-next\n")
            self.assertEqual(branch_info.dev_branch(tmp), "dev-next")
            self.assertEqual(branch_info.label("Aluminum Extrusion", tmp), "Aluminum Extrusion [dev-next]")
            self.assertEqual(branch_info.scoped_id("Courrieu_Extrusions_extrusion", tmp), "Courrieu_Extrusions_extrusion_dev_next")

    def test_main_and_master_are_production(self):
        for branch in ("main", "master"):
            with tempfile.TemporaryDirectory() as tmp:
                os.makedirs(os.path.join(tmp, ".git"))
                with open(os.path.join(tmp, ".git", "HEAD"), "w", encoding="utf-8") as f:
                    f.write(f"ref: refs/heads/{branch}\n")
                self.assertEqual(branch_info.dev_branch(tmp), "")
                self.assertEqual(branch_info.label("Aluminum Extrusion", tmp), "Aluminum Extrusion")


if __name__ == "__main__":
    unittest.main()
