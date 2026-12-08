"""Fictional sample events. days_from_now is applied when seeding."""

SEED_EVENTS = [
    {
        "slug": "cloud-study-meetup",
        "title": "Cloud Study Meetup",
        "description": "Casual evening for people preparing for AWS exams. Bring questions.",
        "venue": "Community Hall A",
        "days_from_now": 7,
        "capacity": 40,
    },
    {
        "slug": "serverless-workshop",
        "title": "Serverless Workshop",
        "description": "Hands-on session about event-driven designs. Laptops recommended.",
        "venue": "Lab Room 2",
        "days_from_now": 14,
        "capacity": 25,
    },
    {
        "slug": "vpc-networking-night",
        "title": "VPC Networking Night",
        "description": "Subnets, route tables and security groups explained with diagrams. Tiny room: only 3 seats, handy for testing the overbooking protection.",
        "venue": "Small Meeting Room",
        "days_from_now": 10,
        "capacity": 3,
    },
    {
        "slug": "storage-deep-dive",
        "title": "Storage Deep Dive",
        "description": "Object, block and file storage compared, with cost trade-offs.",
        "venue": "Auditorium",
        "days_from_now": 21,
        "capacity": 60,
    },
]
