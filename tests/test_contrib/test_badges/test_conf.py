"""The one setting the badges app reads."""

from django.test import override_settings

from mvp_community.contrib.badges import conf


class TestSetting:
    def test_defaults_apply_when_the_setting_is_absent(self, settings) -> None:
        del settings.MVP_COMMUNITY_BADGES

        assert conf.setting("featured_limit") == 3
        assert conf.setting("list_url") == "badges"

    def test_each_key_overrides_alone(self) -> None:
        with override_settings(MVP_COMMUNITY_BADGES={"featured_limit": 5}):
            assert conf.setting("featured_limit") == 5
            assert conf.setting("list_url") == "badges"

        with override_settings(MVP_COMMUNITY_BADGES={"list_url": "all-badges"}):
            assert conf.setting("featured_limit") == 3
            assert conf.setting("list_url") == "all-badges"
