### Changed

- The package's rules now allow models and migrations in a feature that no maintained package provides. Such a feature is its own Django app under `mvp_community.contrib`, which a project adds to `INSTALLED_APPS` separately, so a project that does not use it gets no tables. The notification, mail and activity features still add none.
- Badges are added to the goals and the roadmap.
