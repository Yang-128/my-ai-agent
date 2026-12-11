"""Validated, persistent user preferences."""

import hashlib
import json

from storage import connect, get_user_preferences, set_user_preferences


PREFERENCES_VERSION = 1
DEFAULT_PREFERENCES = {"response_verbosity": "balanced"}
RESPONSE_VERBOSITIES = {"concise", "balanced", "detailed"}


class PreferencesError(ValueError):
    pass


class PreferencesConflict(PreferencesError):
    pass


def validate_preferences(payload):
    if (
        not isinstance(payload, dict)
        or set(payload) != {"version", "preferences"}
        or type(payload["version"]) is not int
        or payload["version"] != PREFERENCES_VERSION
        or not isinstance(payload["preferences"], dict)
        or set(payload["preferences"]) != set(DEFAULT_PREFERENCES)
    ):
        raise PreferencesError("Invalid preferences format.")

    verbosity = payload["preferences"]["response_verbosity"]
    if not isinstance(verbosity, str) or verbosity not in RESPONSE_VERBOSITIES:
        raise PreferencesError("Invalid response verbosity.")

    return {
        "version": PREFERENCES_VERSION,
        "preferences": {"response_verbosity": verbosity},
    }


def _revision(configuration):
    serialized = json.dumps(
        configuration, sort_keys=True, ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def load_preferences(db=None):
    stored = get_user_preferences(db)
    if stored is None:
        configuration = {
            "version": PREFERENCES_VERSION,
            "preferences": dict(DEFAULT_PREFERENCES),
        }
    else:
        configuration = validate_preferences(stored)
    return {**configuration, "revision": _revision(configuration)}


def save_preferences(payload, expected_revision):
    clean = validate_preferences(payload)
    if not isinstance(expected_revision, str):
        raise PreferencesConflict(
            "Reload preferences before saving."
        )

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        stored = get_user_preferences(db)
        current = (
            validate_preferences(stored)
            if stored is not None
            else {
                "version": PREFERENCES_VERSION,
                "preferences": dict(DEFAULT_PREFERENCES),
            }
        )
        if expected_revision != _revision(current):
            raise PreferencesConflict(
                "Preferences changed after they were loaded. Reload before saving."
            )
        set_user_preferences(clean, db)
    return load_preferences()


def reset_preferences(expected_revision):
    return save_preferences(
        {
            "version": PREFERENCES_VERSION,
            "preferences": dict(DEFAULT_PREFERENCES),
        },
        expected_revision,
    )
