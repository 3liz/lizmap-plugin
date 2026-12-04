from lizmap.definitions.definitions import LwcVersions, ReleaseStatus

from .compat import TestCase


class TestDefinitions(TestCase):
    def test_lwc_version_string(self):
        """Test to retrieve LWC version from a string."""
        self.assertEqual(LwcVersions.find("3.8.0"), LwcVersions.Lizmap_3_8)
        self.assertEqual(LwcVersions.find("3.8.2-pre"), LwcVersions.Lizmap_3_8)
        self.assertEqual(LwcVersions.find("3.8.2-pre.5204"), LwcVersions.Lizmap_3_8)
        self.assertEqual(LwcVersions.find("3.10.0"), LwcVersions.Lizmap_3_10)

        # A version which is not supported anymore
        assert LwcVersions.find("3.6.0") is None

        # Check a non-existing release in Python source code
        # The release string can be provided the online JSON file
        # So in production, if the exception is raised, developer need to update the Python plugin
        assert LwcVersions.find("1.0.0") is None

    def test_version_too_old(self):
        """Test the versions older than the oldest supported version."""
        self.assertEqual(LwcVersions.Lizmap_3_7, LwcVersions.oldest())
        self.assertTrue(LwcVersions.is_too_old("3.6.4"))
        self.assertTrue(LwcVersions.is_too_old("3.1.0"))
        self.assertFalse(LwcVersions.is_too_old("3.7.0-rc.1"))
        # Do not confuse LWC 3.1 and 3.10
        self.assertFalse(LwcVersions.is_too_old("3.10.0"))
        self.assertFalse(LwcVersions.is_too_old("4.0.0"))
        # Not a version
        self.assertFalse(LwcVersions.is_too_old("unknown"))

    def test_version_info(self):
        """Test version as a list."""
        assert LwcVersions.Lizmap_3_10.version_info == (3, 10)

    def test_version_comparison(self):
        """Test we can test the version comparaison."""
        self.assertTrue(LwcVersions.Lizmap_3_8 == LwcVersions.Lizmap_3_8)
        self.assertTrue(LwcVersions.Lizmap_3_8 != LwcVersions.Lizmap_3_7)

        self.assertTrue(LwcVersions.Lizmap_3_7 < LwcVersions.Lizmap_3_8)
        self.assertTrue(LwcVersions.Lizmap_3_8 > LwcVersions.Lizmap_3_7)
        self.assertTrue(LwcVersions.Lizmap_3_8 >= LwcVersions.Lizmap_3_8)
        self.assertTrue(LwcVersions.Lizmap_3_7 <= LwcVersions.Lizmap_3_7)

        self.assertEqual(LwcVersions.Lizmap_3_11, LwcVersions.latest())

        # Do not confuse LWC 3.1 and 3.10
        self.assertTrue(LwcVersions.Lizmap_3_10 > LwcVersions.Lizmap_3_9)
        self.assertTrue(LwcVersions.Lizmap_3_9 < LwcVersions.Lizmap_3_10)
        self.assertTrue(LwcVersions.Lizmap_3_10 >= LwcVersions.Lizmap_3_10)
        self.assertTrue(LwcVersions.Lizmap_3_10 <= LwcVersions.Lizmap_3_10)

    def test_release_status(self):
        """Test to retrieve release status."""
        self.assertEqual(ReleaseStatus.SecurityBugfixOnly, ReleaseStatus.find("security_bugfix_only"))
        self.assertEqual(ReleaseStatus.ReleaseCandidate, ReleaseStatus.find("feature_freeze"))
        self.assertEqual(ReleaseStatus.Stable, ReleaseStatus.find("stable"))
        self.assertEqual(ReleaseStatus.Unknown, ReleaseStatus.find("i_dont_know"))
