"""One sample notification per type, for the push previews and Send me this."""

SAMPLES = {
    "reply_received": {
        "subject": "Anna replied to your walk on Hohe Acht",
        "text": (
            "“What a sunrise! Which trail did you take up? "
            "I want to go before the leaves turn.”"
        ),
        "url": "/",
        "metadata": {"image": "demo/push/walk.jpg"},
    },
    "new_follower": {
        "subject": "Marek Nowak started following you",
        "text": "He follows 12 people you know, including Anna and Jonas.",
        "url": "/people/",
        "metadata": {},
    },
    "course_updated": {
        "subject": "Pottery basics has three new lessons",
        "text": "Centring the clay, pulling up the walls, and trimming a foot ring.",
        "url": "/",
        "metadata": {"image": "demo/push/pottery.jpg"},
    },
    "appointment_reminder": {
        "subject": "Wheel session at 15:00",
        "text": "Studio 2, Kastanienallee 12. Bring an apron.",
        "url": "/",
        "metadata": {},
    },
    "security_notice": {
        "subject": "New sign-in from Firefox on Linux",
        "text": "If this wasn't you, change your password now.",
        "url": "",
        "metadata": {},
    },
}
