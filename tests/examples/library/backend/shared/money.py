"""Money is whole cents, as AD-2 says. This is how it is read."""


def euros(cents):
    return f"{cents // 100}.{cents % 100:02}"
