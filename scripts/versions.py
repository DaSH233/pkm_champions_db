"""Numeric release ordering shared by publication and ID history."""
import download


def version(value, game=False):
    download.version(value, game)
    return tuple(map(int, value.replace('-r', '.').split('.')))


def bundle_key(value):
    # All game-based releases follow the former sequence ending at 2.0.0.
    if '-r' in value:
        return (1, *version(download.bundle_version(value), game=True))
    return (0, *version(value))
