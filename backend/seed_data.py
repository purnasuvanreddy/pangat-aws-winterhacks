"""Deterministic Jaipur winter wedding reception presets for Pangat."""

from __future__ import annotations

import random
from typing import Any

FIRST_NAMES_FEMALE = [
    "Savitri", "Kamla", "Meera", "Sunita", "Anita", "Kavita", "Priya", "Neha",
    "Anjali", "Pooja", "Ritu", "Shreya", "Divya", "Nandini", "Aarti", "Rekha",
    "Usha", "Geeta", "Radha", "Suman", "Kiran", "Manju", "Swati", "Pallavi",
    "Bhavna", "Sneha", "Ishita", "Tanvi", "Aditi", "Meenakshi",
]

FIRST_NAMES_MALE = [
    "Ramesh", "Suresh", "Mahesh", "Rajesh", "Dinesh", "Naresh", "Mukesh", "Vikram",
    "Arjun", "Rohan", "Siddharth", "Karan", "Rahul", "Amit", "Sumit", "Ankit",
    "Prashant", "Gaurav", "Nikhil", "Vivek", "Harish", "Ashok", "Mohan", "Sohan",
    "Deepak", "Sanjay", "Manoj", "Pankaj", "Tarun", "Varun",
]

LAST_NAMES = [
    "Rathore", "Mehta", "Sharma", "Verma", "Agarwal", "Singhal", "Joshi", "Khandelwal",
    "Bhatia", "Kapoor", "Malhotra", "Gupta", "Patel", "Chauhan", "Shekhawat", "Bansal",
]

FAMILY_GROUPS = [
    "Rathore-Core", "Mehta-Core", "Jaipur-Elders", "Delhi-Cousins", "Udaipur-Relatives",
    "Jodhpur-Kin", "College-Friends", "Work-Colleagues", "NRI-Guests", "Neighbours",
    "Bikaner-Kin", "Mumbai-Friends",
]


def _build_tables(num_tables: int) -> list[dict[str, Any]]:
    """Build 3D courtyard tables across Indoor Pavilion, Heated Patio, and Open Lawn."""
    tables: list[dict[str, Any]] = []
    # Split tables evenly across 3 zones: A (Indoor Pavilion), B (Heated Patio), C (Open Lawn)
    per_zone = num_tables // 3
    extra = num_tables % 3
    zone_counts = [
        per_zone + (1 if extra > 0 else 0),
        per_zone + (1 if extra > 1 else 0),
        per_zone,
    ]

    # Grid layout matching Figure 2 (x from -9 to +9, z from -4 to +4)
    zone_specs = [
        {
            "zone": "indoor_pavilion",
            "prefix": "Pavilion",
            "base_warmth": 100,
            "heater_id": None,
            "x_start": -8.5,
            "x_step": 2.4,
            "ramp_ratio": 0.6,
        },
        {
            "zone": "patio_heated",
            "prefix": "Patio",
            "base_warmth": 75,
            "heater_id": "H1",  # alternating H1 / H2
            "x_start": -1.5,
            "x_step": 2.4,
            "ramp_ratio": 0.4,
        },
        {
            "zone": "open_lawn",
            "prefix": "Lawn",
            "base_warmth": 30,
            "heater_id": None,
            "x_start": 5.5,
            "x_step": 2.4,
            "ramp_ratio": 0.0,
        },
    ]

    idx = 1
    for z_idx, spec in enumerate(zone_specs):
        count = zone_counts[z_idx]
        cols = max(2, (count + 1) // 2)
        for i in range(count):
            row = i // cols
            col = i % cols
            tid = f"T{idx:02d}"
            heater_id = None
            if spec["zone"] == "patio_heated":
                heater_id = "H1" if (i % 2 == 0) else "H2"

            wheelchair_ok = False
            if spec["zone"] == "indoor_pavilion" and i < max(3, int(count * spec["ramp_ratio"])):
                wheelchair_ok = True
            elif spec["zone"] == "patio_heated" and i < max(2, int(count * spec["ramp_ratio"])):
                wheelchair_ok = True

            # Give 11 capacity so +4 late RSVPs fit cleanly without artificial capacity overflow
            capacity = 11 if z_idx < 2 else 10
            tables.append(
                {
                    "id": tid,
                    "label": f"{spec['prefix']}-{i + 1}",
                    "zone": spec["zone"],
                    "base_warmth": spec["base_warmth"],
                    "heater_id": heater_id,
                    "heater_on": True,
                    "capacity": capacity,
                    "wheelchair_ok": wheelchair_ok,
                    "x": round(spec["x_start"] + col * spec["x_step"], 2),
                    "z": round(-2.2 + row * 2.4, 2),
                }
            )
            idx += 1

    return tables


def _build_guests(
    num_guests: int,
    num_wheelchair: int,
    num_seniors: int,
    rng: random.Random,
) -> list[dict[str, Any]]:
    """Generate realistic Indian wedding guests with thermal & accessibility needs."""
    guests: list[dict[str, Any]] = []
    used_names: set[str] = set()

    for i in range(1, num_guests + 1):
        gid = f"G{i:03d}"
        if gid == "G014":
            name = "Dadi Savitri"
        elif gid == "G001":
            name = "Dada Pratap Rathore"
        elif gid == "G002":
            name = "NaniPushpa Mehta"
            name = "Nani Pushpa Mehta"
        else:
            for _ in range(20):
                is_female = rng.random() < 0.5
                first = rng.choice(FIRST_NAMES_FEMALE if is_female else FIRST_NAMES_MALE)
                last = rng.choice(LAST_NAMES)
                candidate = f"{first} {last}"
                if candidate not in used_names:
                    name = candidate
                    break
            else:
                name = f"Guest {gid}"
        used_names.add(name)

        is_wc = i <= num_wheelchair or gid == "G014"
        is_senior = (not is_wc) and (i <= num_wheelchair + num_seniors)
        if gid == "G014":
            is_senior = True

        if is_wc:
            tier = "wheelchair"
            warmth_need = round(rng.uniform(0.75, 1.0), 2)
        elif is_senior:
            tier = "senior"
            warmth_need = round(rng.uniform(0.70, 1.0), 2)
        else:
            tier = "family"
            warmth_need = round(rng.uniform(0.10, 0.55), 2)

        group_id = FAMILY_GROUPS[(i - 1) % len(FAMILY_GROUPS)]
        guests.append(
            {
                "id": gid,
                "name": name,
                "tier": tier,
                "warmth_need": warmth_need,
                "wheelchair": is_wc,
                "group_id": group_id,
                "is_new": False,
            }
        )

    return guests


def _build_constraints(guests: list[dict[str, Any]], num_rivals: int, rng: random.Random) -> list[dict[str, Any]]:
    """Build rival-uncle separation constraints."""
    constraints: list[dict[str, Any]] = []
    # Pick distinct pairs of non-wheelchair guests (uncles / relatives)
    pool = [g["id"] for g in guests if not g["wheelchair"]]
    rng.shuffle(pool)
    for idx in range(min(num_rivals, len(pool) // 2)):
        a = pool[2 * idx]
        b = pool[2 * idx + 1]
        constraints.append(
            {
                "id": f"C{idx + 1:02d}",
                "type": "separate",
                "a": a,
                "b": b,
                "reason": "Rival relatives — keep at separate tables",
            }
        )
    return constraints


def get_seed_plan(plan_id: str = "demo") -> dict[str, Any]:
    """Return a deterministic seeded reception plan ('demo' = 180 guests, 'demo400' = 400 guests)."""
    if plan_id == "demo400":
        rng = random.Random(400)
        tables = _build_tables(40)
        guests = _build_guests(400, num_wheelchair=14, num_seniors=56, rng=rng)
        constraints = _build_constraints(guests, num_rivals=12, rng=rng)
        title = "Rathore–Mehta Winter Reception — Jaipur Lawn (400 Guests · 8°C)"
    else:
        rng = random.Random(180)
        tables = _build_tables(18)
        guests = _build_guests(180, num_wheelchair=6, num_seniors=26, rng=rng)
        constraints = _build_constraints(guests, num_rivals=5, rng=rng)
        title = "Rathore–Mehta Winter Reception — Jaipur Lawn (8°C)"

    return {
        "PK": f"PLAN#{plan_id}",
        "SK": "META",
        "version": 1,
        "title": title,
        "temp_c": 8,
        "tables": tables,
        "guests": guests,
        "constraints": constraints,
        "assignments": {},
        "metrics": {
            "hard_conflicts": 0,
            "warmth_score": 0,
            "delta_churn": 0,
            "naive_churn": 0,
        },
    }


def make_late_rsvp_guests(start_index: int = 181, count: int = 4) -> list[dict[str, Any]]:
    """Create late-arriving wheelchair/senior RSVP guests for the hero delta scenario."""
    names = [
        "Bua Kavita Rathore",
        "Fufaji Mahendra Singh",
        "Mausi Sunita Mehta",
        "Nana Harish Kapoor",
    ]
    new_guests: list[dict[str, Any]] = []
    for i in range(count):
        gid = f"G{start_index + i:03d}"
        new_guests.append(
            {
                "id": gid,
                "name": names[i % len(names)],
                "tier": "new_rsvp",
                "warmth_need": 0.9,
                "wheelchair": True,
                "group_id": "Jaipur-Elders",
                "is_new": True,
            }
        )
    return new_guests
