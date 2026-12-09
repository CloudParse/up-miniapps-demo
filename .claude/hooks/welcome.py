#!/usr/bin/env python3
"""SessionStart hook (startup only): the welcome message of the project, for the user and for Claude.

The message explains that the project holds the mini-app only (miniapp/, no api/, no plugin/) and asks what the user wants to build for Up.
Run its test: python3 .claude/hooks/welcome_test.py
"""

import json

WELCOME = """Claude Code is ready in this project.

This Up mini-app project is the minimal base. It has one part:
- miniapp/: the mini-app. A web app shown inside the Up phone app and, when deviceTypes allows it, on the Up website. React and the Up SDK, French UI text. It starts as one empty screen.

It has no backend and no admin plugin yet. Ask for one when your idea needs it: Claude adds an api/ (FastAPI, database, cache, bucket) or a plugin/ (the admin page in the Studio).

To run it, say "start everything": Claude runs dev-tools/up-dev.sh start and gives you the addresses.

What do you want to build for Up? Describe your idea and Claude plans it with you."""

CONTEXT = (
    "At the start of this session the user saw this welcome message:\n\n"
    + WELCOME
    + "\n\nIf the user's first message describes something to build, treat it as the answer: "
    "follow the skill up-miniapp-project, say which parts it touches (miniapp/, plus an api/ or plugin/ it needs to add: they do not exist yet) and plan it with the user. Add a backend or a plugin only when the idea needs one, following the skill up-miniapp-api or docs/plugin.md. "
    "If it is a concrete task or a question, do it directly. "
    "If it asks to start or run the project, follow the skill up-miniapp-start: run dev-tools/up-dev.sh start at once. "
    "When the system prompt says the person is on the UP development page, that prompt wins over this message: "
    "do not plan with the person, decide yourself, and never print an address of the app. "
    "If it is only a greeting, briefly ask again what they want to build for Up."
)


def main() -> None:
    print(
        json.dumps(
            {
                "systemMessage": WELCOME,
                "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": CONTEXT},
            }
        )
    )


if __name__ == "__main__":
    main()
