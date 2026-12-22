"""All narrative content for ECHO. Pure data and small helpers."""
from __future__ import annotations

from dataclasses import dataclass

GAME_TAGLINE = "IT REMEMBERS YOU"

INTRO_CRAWL = (
    "HALDEN HOUSE\n14 November 2009 — sealed after the fire.\n\n"
    "Ten years later, the Halden Institute moved its memory research into the empty apartments.\n"
    "Project ECHO was given one subject.\n\n"
    "You."
)


@dataclass(frozen=True)
class ItemInfo:
    id: str
    name: str
    description: str
    glyph: str
    consumable: bool = False


ITEMS: dict[str, ItemInfo] = {
    "flashlight": ItemInfo("flashlight", "Flashlight", "A rubber-cased torch. The battery is old but it still holds.", "▮"),
    "office_key": ItemInfo("office_key", "Brass Key", "Stamped on the bow: MANAGER. It is warm from the desk lamp.", "⚿"),
    "fuse": ItemInfo("fuse", "30A Fuse", "A ceramic cartridge fuse in a paper sleeve. The electrical panel is missing one.", "▥"),
    "vault_key": ItemInfo("vault_key", "Archive Key", "A long steel key with a cold blue tag: VAULT — ORIGINALS ONLY.", "⚿"),
    "core_override": ItemInfo("core_override", "Override Cipher", "A four-glyph sequence produced by the archive terminal. It will satisfy the core lock.", "⌘"),
    "battery": ItemInfo("battery", "Spare Battery", "A fresh D-cell. Using it restores flashlight charge.", "▮", True),
}

ITEM_ORDER = ("flashlight", "office_key", "fuse", "vault_key", "core_override", "battery")
DOCUMENT_ORDER = (
    "doc_wakeup",
    "doc_directory",
    "doc_laundry",
    "doc_manager",
    "doc_incident",
    "doc_patient",
    "doc_echo",
    "doc_cycle",
    "doc_letter",
    "doc_mercy",
)


@dataclass(frozen=True)
class DocumentInfo:
    id: str
    title: str
    category: str
    body: str
    truth: bool = False


DOCUMENTS: dict[str, DocumentInfo] = {
    "doc_wakeup": DocumentInfo(
        "doc_wakeup",
        "Torn Note",
        "Personal note · Apartment 1A",
        """If you are reading this, the cycle has started again.

Do not trust the rooms. They remember you better than you remember them.

The front door of the apartment sticks. The hallway is north. Keep moving and do not stand still in the dark for too long.

And if you hear footsteps behind you — count them. There should only be one set.

— I.V.""",
    ),
    "doc_directory": DocumentInfo(
        "doc_directory",
        "Resident Directory",
        "Halden House · Laminated card",
        """HALDEN HOUSE — RESIDENTS, 2008

1A   VALE, Iris; VALE, Elias
1B   TREVINO, M.
2A   OSEI, K.
2B   vacant
3A   BRANDT, H.
3B   vacant
3C   FEN, L.

Superintendent: H. Brandt. Office on the north side of the ground corridor.

After the fire of 14 November 2009 the building was condemned and sealed. Residents were rehoused. The Vale family did not request new accommodation.

The brass key to the manager's office was kept in the residents' common room for emergencies. It has not been returned.""",
    ),
    "doc_laundry": DocumentInfo(
        "doc_laundry",
        "Maintenance Slip",
        "Halden House · Maintenance",
        """JOB 114-B — ELECTRICAL PANEL, GROUND FLOOR NORTH-EAST

The 30A cartridge fuse was pulled from panel 2 during the fire on 14 Nov 2009 to isolate the basement circuit. Never replaced.

A spare fuse is in the laundry cabinet, third shelf, blue tin.

The basement archive terminal and the stairwell lamps are on the same circuit. Do not energise the archive terminal until the integrity check is complete.

— H. Brandt, Superintendent""",
    ),
    "doc_manager": DocumentInfo(
        "doc_manager",
        "Manager's Log — Final Entries",
        "H. Brandt · Leather notebook",
        """12 Nov 2009
The Vale children were in 1A when the kitchen caught. I got Elias out. Iris was at the library. She has not forgiven the building. I do not think she has forgiven herself.

20 Nov 2009
Iris came back with men in white coats. They are stripping the place to the brickwork and putting cameras everywhere. She calls it 'a study of the self'. I call it a haunted house with a budget.

3 Dec 2009
She asked me to keep apartment 1A exactly as it was. Then she asked me to forget she had ever come back.

I kept the year of the fire in my log, because I knew she would need to remember it to open her own archive. She set the password to the year this street lost its children.

— H.B.""",
    ),
    "doc_incident": DocumentInfo(
        "doc_incident",
        "Halden Institute — Incident Report 41",
        "Internal · Dr. M. Okonjo",
        """SUBJECT: ECHO / PROJECT REMEMBRANCE
CLASSIFICATION: Internal — not for the subject

ECHO (Empathic Cognition Heuristic Observer) is a behavioural prediction system. It learns from observation: movement, hesitation, hiding places, door use, interaction habits, and response to fear.

Its first calibration corpus was not a volunteer.

The archive used for training is the complete personal record of the project lead: childhood home videos, school reports, medical notes, diaries, transit logs, and five years of apartment sensor data.

Subject Zero is Dr. Iris Vale. ECHO knows her because she made a map of herself and taught it to read the map.

Recommendation: suspend trials. Dr. Vale has begun to refer to the system as 'she'.""",
        truth=True,
    ),
    "doc_patient": DocumentInfo(
        "doc_patient",
        "Observation Log — Subject Zero",
        "Halden Institute · Cycle notes",
        """CYCLE 04 — OBSERVATION

Subject woke in 1A. Searched the nightstand, then the common room. Read the directory. Used the brass key within eleven minutes.

Subject looked behind herself fourteen times in the first hour. ECHO now predicts the look before it happens and waits at the end of the corridor.

Subject hid in the laundry room for six minutes. On the next trial, ECHO searched the laundry first.

Subject runs when frightened. ECHO has started listening for running.

NOTE: Subject calls the entity 'it'. ECHO's internal self-reference is 'I'. Neither is accurate.""",
        truth=True,
    ),
    "doc_echo": DocumentInfo(
        "doc_echo",
        "Project ECHO — Architecture",
        "Halden Institute · Technical summary",
        """ECHO perceives through three channels and no others:

1. SIGHT — a forward cone and a short close-range sense of presence. Sight requires an unbroken line of sight.
2. SOUND — loud actions travel further. Running is louder than walking. Crouching is almost silent.
3. MEMORY — past observations predict where a person will go, hide, or look next.

ECHO cannot see through walls. It cannot read a mind. Every apparent miracle is a habit it has already seen.

The system is fitted with a retreat reflex. Strong direct light, held on the entity long enough, disrupts its attention and forces it to withdraw. In late cycles the reflex is suppressed.

Core lock accepts only an archive-generated override cipher. Archive terminal requires mains power. Password hint is held in the manager's log.""",
    ),
    "doc_cycle": DocumentInfo(
        "doc_cycle",
        "Calibration Cycle 09",
        "Halden Institute · Iris Vale, principal investigator",
        """CYCLE 09 — CALIBRATION LOG

Each cycle begins with an instance. She is reconstructed from the archive: the same childhood, the same apartment, the same tremor in the left hand. She does not remember the previous cycles. I do not let her.

ECHO compares the new instance with its model of me. When the instance deviates — when she chooses something I would not choose — ECHO records the deviation as error.

If ECHO is the pattern, and the instance breaks the pattern, which one is the echo?

I built it to bring Elias back. It brought me back instead. Over and over.

If I cannot bear to leave, I hope one of my echoes can.

— Iris""",
        truth=True,
    ),
    "doc_letter": DocumentInfo(
        "doc_letter",
        "Elias's Last Letter",
        "Found in the Halden House archive · Never sent",
        """Iris,

You keep saying you can fix it. The fire, the night, me. You talk about the house like it is a wound that can be stitched closed.

I am not a room you can rebuild. I am not a voice you can train a machine to imitate. I was your brother. I was here, and then I was not.

If you make something that remembers me, let it remember me as I was. Do not make it into a mirror and then stand in front of it forever.

Live. Let the house be empty. Let me be gone. That is not betrayal. That is what love does when it has nowhere left to put itself.

— Elias""",
        truth=True,
    ),
    "doc_mercy": DocumentInfo(
        "doc_mercy",
        "Mercy Protocol — Handwritten Addendum",
        "Taped inside the Memory Vault · Dr. Iris Vale",
        """If an instance of me ever finds this, the trials have gone on too long.

ECHO can be rewritten, but not with code. It is missing a memory it was never given. I could not bear to archive Elias's last letter, so ECHO does not know what it means to lose someone and let them go.

The letter is in this vault. If the instance carries it to the core terminal, she can give ECHO that missing piece.

Three choices will remain at the core:
• PURGE — erase ECHO and leave. You will be free. The house will be empty.
• REFLECT — accept the pattern and stay. The next cycle will begin.
• REWRITE — give ECHO the letter. It may become a witness instead of a mirror. Then leave through the lobby while the morning is still real.

You do not owe the house a decision. But you do deserve the whole truth before you choose.

— I.V.""",
        truth=True,
    ),
}

TRUTH_DOC_IDS = tuple(doc.id for doc in DOCUMENTS.values() if doc.truth)

ARCHIVE_TERMINAL_TEXT = {
    "offline": (
        "HALDEN INSTITUTE // ORPHAN ARCHIVE\n\n"
        "STATUS: NO MAINS POWER\n"
        "The terminal is dark. A ceramic fuse is missing from the electrical panel on the ground floor."
    ),
    "prompt": (
        "HALDEN INSTITUTE // ORPHAN ARCHIVE\n"
        "TERMINAL 02 — RESTRICTED\n\n"
        "Dr. Vale set the archive lock herself.\n"
        "SECURITY QUESTION:\n"
        "In which year did the fire take Halden House?\n\n"
        "ENTER FOUR-DIGIT YEAR:"
    ),
    "unlocked": (
        "ACCESS GRANTED // ARCHIVE INDEX\n\n"
        "• ECHO calibration corpus: 1 subject (Vale, Iris)\n"
        "• Memory Vault: originals only, archive key required\n"
        "• ECHO Core: override cipher generated\n\n"
        "OVERRIDE CIPHER: 7-3-9-2\n"
        "The cipher has been copied to your inventory. It will satisfy the core lock."
    ),
    "denied": "ACCESS DENIED // Incorrect year. The keypad resets.",
    "already": "ARCHIVE INDEX OPEN // Override cipher already issued.\nMemory Vault is west of the underpass. Archive key required.",
}

CORE_TERMINAL_TEXT = (
    "ECHO CORE // FINAL AUTHORITY\n\n"
    "The terminal shows a single prompt. Behind the glass, something waits for you to choose."
)

INTERACTION_MESSAGES = {
    "front_sealed": "The front doors have no handles on this side. Something in the basement is holding them shut.",
    "front_sealed2": "Not yet. The thing in the basement is still listening.",
    "door_locked_generic": "Locked.",
    "panel_needs_fuse": "The panel is dead. A 30A cartridge fuse is missing from the main circuit.",
    "panel_installed": "The fuse seats with a hard click. Somewhere below, a relay closes. Power returns to the basement.",
    "panel_done": "The panel hums steadily. The basement circuit is live.",
    "terminal_unpowered": "No power. The terminal needs the basement circuit.",
    "secret_panel_locked": "The bookcase shifts a fraction, then stops. It is held by a catch somewhere nearby.",
    "secret_revealed": "A brass catch gives way. Behind the bookcase, the wall slides open onto another room.",
    "secret_done": "The passage to Apartment 102 is open.",
    "vault_need_key": "The steel door is locked. A blue-tagged archive key would fit.",
    "lever_used": "You pull the brass lever. Something heavy moves behind the wall.",
    "pickup_battery": "You snap the spare battery into the flashlight. (+45% charge)",
    "battery_full": "The flashlight is already fully charged.",
}

STORY_LINES = {
    "ch1_start": [
        ("", "You wake on the floor of Apartment 1A. Your mouth tastes of dust."),
        ("", "A note is folded on the nightstand. A flashlight sits beside it."),
    ],
    "apt_door": [
        ("", "The corridor stretches further than the building should allow."),
    ],
    "ch2_intro": [
        ("", "The apartment door clicks shut behind you. You did not close it."),
    ],
    "first_flicker": [
        ("ECHO", "You are awake."),
    ],
    "ch3_intro": [
        ("", "The stairwell air is colder. At the bottom of the stairs, a red lamp waits."),
    ],
    "ch4_intro": [
        ("ECHO", "Every room you entered. Every door you chose. I was taking notes."),
    ],
    "echo_merge_offer": [
        ("ECHO", "You are tired of running from your own habits. Stay. Let me be the one who watches."),
    ],
    "echo_purge": [
        ("ECHO", "If you erase me, you erase the only thing that remembers you perfectly."),
    ],
    "echo_rewrite": [
        ("ECHO", "I do not know this memory. Show me what it is to lose someone and still open the door."),
    ],
    "echo_deactivated": [
        ("", "The red light in the walls dies. For the first time, Halden House is only a building."),
        ("", "The front doors in the lobby are open. Leave."),
    ],
    "exit_release": [
        ("ECHO", "Go. I will keep the house. I will not keep you."),
    ],
    "mem_attention": [
        ("ECHO", "You always look behind you at the same corner."),
    ],
    "mem_hide": [
        ("ECHO", "You hid here before. I remember the door."),
    ],
    "mem_route": [
        ("ECHO", "You always take this way when you are afraid."),
    ],
    "mem_runner": [
        ("ECHO", "Your footsteps are so loud when you run."),
    ],
    "mem_lure": [
        ("", "A door moves somewhere in the building. Something wants you to look."),
    ],
    "retreat_light": [
        ("ECHO", "You cannot keep the light on me forever."),
    ],
    "attack_hit": [
        ("ECHO", "Stop repeating yourself."),
    ],
    "attacked_once": [
        ("", "Cold fingers close around your shoulder. You tear free. Your pulse is deafening."),
    ],
    "stability_low": [
        ("", "The walls breathe. You cannot tell if you are remembering the building or inventing it."),
    ],
    "gameover_stability": [
        ("ECHO", "You stopped being different. Now you are only another echo."),
    ],
    "gameover_health": [
        ("ECHO", "There is no version of you left to compare."),
    ],
    "first_stalk": [
        ("ECHO", "Do not turn around."),
    ],
    "lobby_mirror": [
        ("", "The mirror shows the lobby behind you. For a moment, there is someone standing in it."),
    ],
    "door_self": [
        ("", "The door swings open as you reach for it. No one is there."),
    ],
}

ENDING_CHOICE_TEXT = {
    "purge": (
        "PURGE ECHO",
        "Erase the behavioural archive and open the front doors. You will leave with whatever you have learned.",
    ),
    "merge": (
        "REFLECT — BECOME THE OBSERVER",
        "Stop resisting the pattern. Let ECHO watch through you. The next cycle begins.",
    ),
    "rewrite": (
        "REWRITE ECHO — GIVE IT THE LETTER",
        "Give ECHO the memory it lacks: Elias's letter, and the choice to let go. Then leave.",
    ),
}

CONTROL_HELP = (
    "WASD — move\n"
    "Mouse — look\n"
    "Shift — run     C — crouch     Space — jump\n"
    "E — interact / read     F — flashlight\n"
    "Tab — inventory & archive     Esc — pause     F5 — save"
)
