"""The colors and layout of the terminal app: the dark mode of the web app
(frontend/src/styles/tokens.css), where maroon is worked and gold is changed."""

from textual.theme import Theme

PAGE = "#27101b"
CARD = "#341926"
QUIET = "#442433"
LINE = "#573141"
EDGE = "#987482"
INK = "#ecdde2"
SOFT = "#c2a4af"
MAROON = "#832a49"
ROSE = "#d997aa"
GOLD = "#b58639"
GOLD_INK = "#dbb26c"
ON_GOLD = "#2c1a00"
ERROR = "#e58a76"

THEME = Theme(
    name="socks", dark=True, primary=MAROON, secondary=GOLD, accent=GOLD_INK, foreground=INK,
    background=PAGE, surface=CARD, panel=QUIET, success=ROSE, warning=GOLD_INK, error=ERROR,
    variables={
        "footer-background": PAGE, "footer-key-foreground": GOLD_INK, "footer-key-background": PAGE,
        "footer-description-foreground": SOFT, "footer-description-background": PAGE,
        "footer-item-background": PAGE,
        "input-cursor-background": INK, "input-cursor-foreground": PAGE,
        "input-selection-background": MAROON,
        "scrollbar": LINE, "scrollbar-hover": EDGE, "scrollbar-active": EDGE,
        "scrollbar-background": PAGE, "scrollbar-background-hover": PAGE,
        "scrollbar-background-active": PAGE, "scrollbar-corner-color": PAGE,
    },
)

CSS = f"""
Screen {{ background: {PAGE}; color: {INK}; }}
Page {{ align-horizontal: center; }}
#page {{ width: 100%; max-width: 78; height: 1fr; padding: 1 1 0 1; }}
Footer {{ padding: 0 1; }}

.title {{ text-style: bold; color: {INK}; margin-bottom: 1; }}
.soft {{ color: {SOFT}; }}
.gold {{ color: {GOLD_INK}; }}
.wrong {{ color: {ERROR}; }}

#head {{ height: auto; margin-bottom: 1; }}
#head SockView {{ margin: 0 3 0 1; }}
#words {{ height: auto; width: 1fr; padding-top: 2; }}

Picker {{ height: 1fr; }}
Picker Input, .box {{ background: {PAGE}; border: round {EDGE}; padding: 0 1; }}
Picker Input:focus, .box:focus {{ background-tint: transparent; background: {PAGE}; border: round {ROSE}; }}
Picker .nothing {{ color: {SOFT}; padding: 0 2; display: none; }}
OptionList, OptionList:focus {{ background-tint: transparent; background: {PAGE}; border: none; padding: 0 1; height: auto; max-height: 100%; }}
OptionList > .option-list--option {{ color: {INK}; padding: 0 1; }}
OptionList > .option-list--option-hover {{ background: {CARD}; }}
OptionList > .option-list--option-highlighted,
OptionList:focus > .option-list--option-highlighted {{ background: {MAROON}; color: {INK}; text-style: none; }}

Choices {{ height: auto; margin-top: 1; }}
Choices Button {{ width: 16; height: 3; margin-right: 2; border: none; background: {QUIET}; color: {INK}; }}
Choices Button:hover {{ background: {LINE}; }}
Choices Button:focus {{ background: {MAROON}; text-style: bold; background-tint: transparent; }}

Calendar {{ height: 9; }}
Calendar #weeks {{ grid-size: 8 2; grid-columns: 1fr 1fr 1fr 1fr 1fr 1fr 1fr 6; grid-rows: 4; grid-gutter: 1 1; height: 9; }}
DayTile {{ height: 4; background: {CARD}; color: {SOFT}; border: round {CARD}; content-align: center middle; text-align: center; }}
DayTile.worked {{ background: {MAROON}; color: #f8e6eb; border: round {MAROON}; }}
DayTile.changed {{ background: {GOLD}; color: {ON_GOLD}; border: round {GOLD}; }}
DayTile.missed {{ background: {CARD}; color: {GOLD_INK}; border: round {GOLD}; }}
DayTile.here {{ border: round {EDGE}; }}
Calendar:focus DayTile.here {{ border: round {INK}; text-style: bold; }}
.week {{ height: 4; padding-bottom: 1; content-align: right middle; color: {SOFT}; }}
#total {{ text-align: right; text-style: bold; }}
#day {{ height: 1; margin-top: 1; }}
#what {{ height: auto; max-height: 5; display: none; }}
#hours {{ background: {PAGE}; border: round {ROSE}; padding: 0 1; display: none; }}
#hours:focus {{ background-tint: transparent; background: {PAGE}; border: round {ROSE}; }}
#read {{ height: 1; padding: 0 2; }}

Field {{ height: auto; }}
Field > Horizontal {{ height: 1; }}
Field .label {{ width: 15; color: {SOFT}; }}
Field Input {{ width: 30; background: {CARD}; border: none; height: 1; padding: 0 1; }}
Field Input:focus {{ background: {QUIET}; border: none; background-tint: transparent; }}
Field.here .label {{ color: {GOLD_INK}; }}
Field .note {{ width: 1fr; color: {SOFT}; padding-left: 2; }}
Field .wrong {{ display: none; padding-left: 15; }}
#fields {{ height: 1fr; }}

Confirm {{ align: center middle; background: {PAGE} 60%; }}
Confirm > Vertical {{ width: 56; height: auto; background: {CARD}; border: round {EDGE}; padding: 1 2; }}

#result {{ height: auto; }}
#result SockView {{ margin: 0 4 0 1; }}
#facts {{ height: auto; width: 1fr; padding-top: 1; }}
#big {{ text-style: bold; color: {GOLD_INK}; }}
Toast {{ background: {QUIET}; color: {INK}; border-left: outer {ROSE}; }}
Toast.-error {{ border-left: outer {ERROR}; }}
"""
