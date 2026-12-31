### Fixed

- Push notifications are sent again in a project whose user model has a UUID primary key. Building the push's Mark as read link failed for those users, so every push but the one sent when push is turned on was dropped.
