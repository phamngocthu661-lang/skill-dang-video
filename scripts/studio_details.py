"""Per-video options confirmed by the operator. Unspecified fields stay untouched."""

import json
import time

import studio as st
from human_actions import Editor, check, until
from studio_account import attr, reveal_option

D = st.D
LANG = D + "ytcp-form-language-input#language-input"
PLACE = D + "ytcp-form-location#location input"
DECLARATIONS = {
    "paid_promotion": D + "[role=radio][name=VIDEO_PAID_PRODUCT_PLACEMENT_NO]",
    "altered_content": D + "[role=radio][name=VIDEO_HAS_ALTERED_CONTENT_NO]",
}
LABEL = "e.innerText.normalize('NFC').trim()"
LOCATION_OPTIONS = (
    "ytcp-text-menu tp-yt-paper-item[role=option],tp-yt-paper-listbox [role=option]"
)


def apply_details(u, j, options):
    """Only called for explicit per-video metadata, after the tags section opens."""

    def verify():
        u.guard()
        return st.current(u, j)

    def read(selector, expr=LABEL):
        return attr(u, selector, expr)

    def choose(css, label):
        selector = st.select(u, css, LABEL + "===" + json.dumps(label))
        reveal_option(u, selector)
        verify()
        check(read(selector) == label, "OPTION_CHANGED")
        u.click(selector)

    def language():
        return (read(LANG) or "").split("\n")[-1]

    def place():
        return read(PLACE, "e.value.normalize('NFC').trim()")

    def pick(selector):
        st.reveal(u, selector)
        verify()
        u.click(selector)

    verify()
    if (
        read(D + "#tags-container input#text-input", "!!e.getClientRects().length")
        is not True
    ):
        selector = D + "#toggle-button"
        check(
            (read(selector) or "").lower()
            in ("hiện thêm", "hiển thị thêm", "show more"),
            "ADVANCED_CONTROL_NOT_FOUND",
        )
        pick(selector)
    for key, selector in DECLARATIONS.items():
        if key not in options:
            continue
        check(options[key] is False, "DECLARATION_UNSUPPORTED")
        if read(selector, "e.ariaChecked") != "true":
            st.reveal(u, selector)
            verify()
            check((read(selector) or "").startswith("Không"), "DECLARATION_CHANGED")
            u.click(selector)
        check(read(selector, "e.ariaChecked") == "true", "DECLARATION_UNCONFIRMED")
    if "language" in options and language() != options["language"]:
        check(options["language"] == "Tiếng Việt", "LANGUAGE_UNSUPPORTED")
        pick(LANG)
        choose(
            "tp-yt-paper-item,ytcp-text-menu [role=option],ytcp-text-menu [role=menuitem],"
            "[role=listbox] [role=option]",
            options["language"],
        )
        until(lambda: language() == options["language"], "LANGUAGE_UNCONFIRMED", 5)
    if "location" in options:
        label = options["location"]
        check(label == "Việt Nam", "LOCATION_UNSUPPORTED")
        pick(PLACE)
        with Editor(u, PLACE) as editor:
            editor.type_text(label)
        check(place() == label, "LOCATION_INPUT")
        choose(LOCATION_OPTIONS, label)
        until(
            lambda: (
                not u.js(
                    "[...document.querySelectorAll("
                    + json.dumps(LOCATION_OPTIONS)
                    + ")].some(e=>e.getClientRects().length>0)"
                )
            ),
            "LOCATION_MENU_OPEN",
            5,
        )
    time.sleep(0.7)
    verify()
    for key, selector in DECLARATIONS.items():
        if key in options:
            check(read(selector, "e.ariaChecked") == "true", "DECLARATION_UNCONFIRMED")
    if "language" in options:
        check(language() == options["language"], "LANGUAGE_UNCONFIRMED")
    if "location" in options:
        check(place() == options["location"], "LOCATION_UNCONFIRMED")
