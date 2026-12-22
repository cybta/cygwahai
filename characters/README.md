# Story characters

One file per character, named after them (`mira-vasquez.md`). Cygwah never reads this
README as a character. Edit the files here in Notepad, or in ⚙ Settings → Characters.

Start a story with the ones you want:

    /story mira tom: they find a stowaway in the cargo bay
    /story mira                      (then type your first direction)
    /story a heist in 1920s Chicago  (no saved characters: a fresh story)

A name is the file name or any word of the `# Name` heading. Keep each sheet short
(about 10 lines, 100 to 200 tokens): the everyday model only remembers ~3,000 words of
the whole chat, and every character you load takes some of that.

The format (any lines work, these are just a good start):

    # Full Name
    - Age:
    - Looks:
    - Personality:
    - Hobbies:
    - Speech:
    - History:
    - Relationships:

The sheets are copied into a story when it starts, so editing a file changes new
stories, not ones already going. Your characters are in .gitignore (like memory.md).
A deleted character moves to `deleted\`.
