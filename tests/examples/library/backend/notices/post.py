from shared import database, tenant


def deliver(reader, text):
    with open(database.folder() / "letters.txt", "a", encoding="utf-8", newline="\n") as letters:
        letters.write(f"{tenant.current_town()}, {reader.name}\n{text}\n")
