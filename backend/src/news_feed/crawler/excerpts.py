MAX_EXCERPT_CHARACTERS = 300
THAI_LEADING_VOWELS = frozenset("เแโใไ")
THAI_FOLLOWING_VOWELS_AND_MARKS = frozenset(
    "\N{THAI CHARACTER SARA A}"
    "\N{THAI CHARACTER MAI HAN-AKAT}"
    "\N{THAI CHARACTER SARA AA}"
    "\N{THAI CHARACTER SARA AM}"
    "\N{THAI CHARACTER SARA I}"
    "\N{THAI CHARACTER SARA II}"
    "\N{THAI CHARACTER SARA UE}"
    "\N{THAI CHARACTER SARA UEE}"
    "\N{THAI CHARACTER SARA U}"
    "\N{THAI CHARACTER SARA UU}"
    "\N{THAI CHARACTER PHINTHU}"
    "\N{THAI CHARACTER LAKKHANGYAO}"
    "\N{THAI CHARACTER MAITAIKHU}"
    "\N{THAI CHARACTER MAI EK}"
    "\N{THAI CHARACTER MAI THO}"
    "\N{THAI CHARACTER MAI TRI}"
    "\N{THAI CHARACTER MAI CHATTAWA}"
    "\N{THAI CHARACTER THANTHAKHAT}"
    "\N{THAI CHARACTER NIKHAHIT}"
    "\N{THAI CHARACTER YAMAKKAN}"
)


def shorten(text: str, max_characters: int) -> str:
    if len(text) <= max_characters:
        return text
    end = max_characters
    while end > 0 and _is_inside_thai_syllable(text, end):
        end -= 1
    return text[:end].rstrip()


def _is_inside_thai_syllable(text: str, position: int) -> bool:
    return (
        text[position] in THAI_FOLLOWING_VOWELS_AND_MARKS
        or text[position - 1] in THAI_LEADING_VOWELS
    )
