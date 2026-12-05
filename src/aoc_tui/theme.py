from typing import Any, ClassVar

from pygments.style import Style as PygmentsStyle
from pygments.token import (
    Comment,
    Error,
    Generic,
    Keyword,
    Literal,
    Name,
    Number,
    Operator,
    Punctuation,
    String,
    Token,
)
from pygments.token import Text as TokenText
from textual.theme import Theme

# Gruvbox Material Mix Medium (Dark) palette — sainnhe/gruvbox-material
BG_DIM = "#1b1b1b"
BG0 = "#282828"
BG1 = "#32302f"
BG2 = "#3a3735"
BG3 = "#45403d"
BG4 = "#504945"
BG5 = "#5a524c"

FG0 = "#e2cca9"
FG1 = "#e2cca9"

RED = "#f2594b"
ORANGE = "#f28534"
YELLOW = "#e9b143"
GREEN = "#b0b846"
AQUA = "#8bba7f"
BLUE = "#80aa9e"
PURPLE = "#d3869b"

GREY0 = "#7c6f64"
GREY1 = "#928374"
GREY2 = "#a89984"

GRUVBOX_MATERIAL_MIX_MEDIUM = Theme(
    name="gruvbox-material-mix-medium",
    primary=YELLOW,
    secondary=BLUE,
    accent=ORANGE,
    warning=YELLOW,
    error=RED,
    success=GREEN,
    foreground=FG0,
    background=BG0,
    surface=BG1,
    panel=BG_DIM,
    dark=True,
    variables={
        "border": BG3,
        "border-blurred": BG3,
        "block-cursor-background": BG3,
        "block-cursor-foreground": YELLOW,
        "block-cursor-text-style": "bold",
        "block-cursor-blurred-background": BG2,
        "block-cursor-blurred-foreground": FG0,
        "block-cursor-blurred-text-style": "bold",
        "block-hover-background": BG2,
        "footer-background": BG_DIM,
        "footer-key-foreground": YELLOW,
        "footer-description-foreground": GREY2,
        "footer-item-background": BG_DIM,
        "scrollbar": BG5,
        "scrollbar-hover": GREY0,
        "scrollbar-active": YELLOW,
        "scrollbar-background": BG0,
        "scrollbar-background-hover": BG0,
        "scrollbar-background-active": BG0,
        "input-selection-background": BG3,
    },
)


class GruvboxMaterialMixStyle(PygmentsStyle):
    name = "gruvbox-material-mix-medium"
    background_color = BG0
    highlight_color = BG2

    styles: ClassVar[dict[Any, str]] = {
        Token: FG0,
        TokenText: FG0,
        Punctuation: GREY2,
        Comment: f"italic {GREY1}",
        Comment.Preproc: f"noitalic {PURPLE}",
        Comment.Special: f"bold italic {YELLOW}",
        Keyword: RED,
        Keyword.Constant: PURPLE,
        Keyword.Declaration: ORANGE,
        Keyword.Namespace: RED,
        Keyword.Pseudo: ORANGE,
        Keyword.Type: YELLOW,
        Operator: ORANGE,
        Operator.Word: RED,
        Name: FG0,
        Name.Builtin: BLUE,
        Name.Builtin.Pseudo: PURPLE,
        Name.Class: YELLOW,
        Name.Constant: PURPLE,
        Name.Decorator: ORANGE,
        Name.Exception: RED,
        Name.Function: GREEN,
        Name.Function.Magic: AQUA,
        Name.Namespace: YELLOW,
        Name.Property: BLUE,
        Name.Variable.Magic: PURPLE,
        Literal: PURPLE,
        Number: PURPLE,
        String: AQUA,
        String.Affix: ORANGE,
        String.Doc: f"italic {GREY1}",
        String.Escape: ORANGE,
        String.Interpol: YELLOW,
        String.Regex: YELLOW,
        Generic.Deleted: RED,
        Generic.Emph: "italic",
        Generic.Heading: f"bold {YELLOW}",
        Generic.Inserted: GREEN,
        Generic.Strong: "bold",
        Generic.Subheading: f"bold {ORANGE}",
        Error: f"bold {RED}",
    }
