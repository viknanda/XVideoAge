#!/usr/bin/env python3
"""
Ultra-snappy, zero-WebKit Apple Shortcut (.shortcut) for checking how old an
embedded X/Twitter video really is — built for fast, back-to-back runs in the
iOS X app Share Sheet without ever hanging.

Why this never hangs on iOS:
- Zero Quick Look / WebKit / HTML rendering (which stalls iOS Share Extensions
  on back-to-back runs).
- Single ~3 KB FxTwitter JSON request + optional Gemini Flash (Google
  Search grounding) web-date check on the ~30 KB thumbnail.
- Pure native one-tap iOS Alert (no extra OK -> Safari handoff).
"""
from __future__ import annotations

import argparse
import plistlib
import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Union

# Shortcuts WFControlFlowMode constants
FLOW_IF = 0
FLOW_ELSE = 1
FLOW_END = 2

# Shortcuts WFCondition constants
COND_LT = 0
COND_GT = 2
COND_HAS_VALUE = 100
COND_NO_VALUE = 101

# Twitter/X Snowflake constants
TWITTER_EPOCH_SEC = 1288834974.657
SNOWFLAKE_DIVISOR = 4194304000  # 2^22 * 1000

GEMINI_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
)


def uid() -> str:
    return str(uuid.uuid4()).upper()


class _TokenMixin:
    """Shared Shortcuts attachment/variable wrapping for ActionOutput and VarRef."""

    def ref(self) -> dict[str, Any]:
        raise NotImplementedError

    def token(self) -> dict[str, Any]:
        return {"Value": self.ref(), "WFSerializationType": "WFTextTokenAttachment"}

    def cond_input(self) -> dict[str, Any]:
        return {"Type": "Variable", "Variable": self.token()}


@dataclass(frozen=True)
class ActionOutput(_TokenMixin):
    """Reference to the output of a specific Shortcuts action."""

    uuid: str
    name: str = ""

    def ref(self) -> dict[str, Any]:
        d: dict[str, Any] = {"Type": "ActionOutput", "OutputUUID": self.uuid}
        if self.name:
            d["OutputName"] = self.name
        return d


@dataclass(frozen=True)
class VarRef(_TokenMixin):
    """Reference to a named Shortcuts variable."""

    name: str

    def ref(self) -> dict[str, Any]:
        return {"Type": "Variable", "VariableName": self.name}


TokenLike = Union[ActionOutput, VarRef]


def _to_ref(part: Any) -> Any:
    if isinstance(part, (ActionOutput, VarRef)):
        return part.ref()
    return part


def _to_token(val: TokenLike) -> dict[str, Any]:
    return val.token()


def text_with_tokens(parts: list[Any]) -> dict[str, Any]:
    string = ""
    attachments: dict[str, Any] = {}
    for part in parts:
        if isinstance(part, str):
            string += part
        else:
            # NSString ranges use UTF-16 code units (emojis like 🔴/🔁 count as 2)
            pos = len(string.encode("utf-16-le")) // 2
            string += "\uFFFC"
            attachments[f"{{{pos}, 1}}"] = _to_ref(part)
    return {
        "Value": {"string": string, "attachmentsByRange": attachments},
        "WFSerializationType": "WFTextTokenString",
    }


def dict_field_value(pairs: list[tuple[str, list[Any]]]) -> dict[str, Any]:
    """Build a Shortcuts WFDictionaryFieldValue (used for HTTP headers, etc.)."""
    items = [
        {
            "WFItemType": 0,
            "WFKey": text_with_tokens([k]),
            "WFValue": text_with_tokens(v_parts),
        }
        for k, v_parts in pairs
    ]
    return {
        "Value": {"WFDictionaryFieldValueItems": items},
        "WFSerializationType": "WFDictionaryFieldValue",
    }


class ShortcutBuilder:
    """Fluent builder that manages action UUIDs and control-flow blocks."""

    def __init__(self) -> None:
        self.actions: list[dict[str, Any]] = []

    def _emit(
        self,
        identifier: str,
        params: dict[str, Any],
        output_name: str = "",
        with_uuid: bool = True,
    ) -> ActionOutput:
        action_uuid = uid() if with_uuid else ""
        if with_uuid:
            params = {"UUID": action_uuid, **params}
        self.actions.append(
            {
                "WFWorkflowActionIdentifier": identifier,
                "WFWorkflowActionParameters": params,
            }
        )
        return ActionOutput(action_uuid, output_name)

    def match_text(
        self, input_parts: list[Any], pattern: str, case_sensitive: bool = False
    ) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.text.match",
            {
                "text": text_with_tokens(input_parts),
                "WFMatchTextPattern": pattern,
                "WFMatchTextCaseSensitive": case_sensitive,
            },
            "Matches",
        )

    def replace_text(
        self,
        input_parts: list[Any],
        find: str,
        replace: str,
        regex: bool = False,
    ) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.text.replace",
            {
                "WFInput": text_with_tokens(input_parts),
                "WFReplaceTextFind": find,
                "WFReplaceTextReplace": replace,
                "WFReplaceTextCaseSensitive": True,
                "WFReplaceTextRegularExpression": regex,
            },
            "Updated Text",
        )

    def first_item(self, input_val: TokenLike) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.getitemfromlist",
            {
                "WFInput": _to_token(input_val),
                "WFItemSpecifier": "First Item",
            },
            "Item from List",
        )

    def download_url(self, url_parts: list[Any]) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.downloadurl",
            {"WFURL": text_with_tokens(url_parts)},
            "Contents of URL",
        )

    def post_json(
        self,
        url_parts: list[Any],
        headers: list[tuple[str, list[Any]]],
        body_val: TokenLike,
    ) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.downloadurl",
            {
                "WFURL": text_with_tokens(url_parts),
                "WFHTTPMethod": "POST",
                "WFHTTPBodyType": "File",
                "WFRequestVariable": _to_token(body_val),
                "WFHTTPHeaders": dict_field_value(headers),
            },
            "Contents of URL",
        )

    def base64_encode(self, input_val: TokenLike) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.base64encode",
            {
                "WFInput": _to_token(input_val),
                "WFEncodeMode": "Encode",
                "WFBase64LineBreakMode": "None",
            },
            "Base64 Encoded",
        )

    def dict_value(self, input_val: TokenLike, key: str) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.getvalueforkey",
            {"WFInput": _to_token(input_val), "WFDictionaryKey": key},
            "Dictionary Value",
        )

    def text(self, parts: list[Any]) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.gettext",
            {"WFTextActionText": text_with_tokens(parts)},
            "Text",
        )

    def set_var(self, name: str, value: TokenLike) -> VarRef:
        self._emit(
            "is.workflow.actions.setvariable",
            {"WFVariableName": name, "WFInput": _to_token(value)},
            with_uuid=False,
        )
        return VarRef(name)

    def math(self, input_val: TokenLike, op: str, operand: float | int) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.math",
            {
                "WFInput": _to_token(input_val),
                "WFMathOperation": op,
                "WFMathOperand": operand,
            },
            "Calculation Result",
        )

    def round_down(self, input_val: TokenLike) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.round",
            {
                "WFInput": _to_token(input_val),
                "WFRoundMode": "Always Round Down",
                "WFRoundTo": "Ones Place",
            },
            "Rounded Number",
        )

    def date_specified(self, date_str: str) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.date",
            {"WFDateActionMode": "Specified Date", "WFDateActionDate": date_str},
            "Date",
        )

    def adjust_date_add_sec(self, base_date: TokenLike, sec_val: TokenLike) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.adjustdate",
            {
                "WFDate": text_with_tokens([base_date]),
                "WFAdjustOperation": "Add",
                "WFDuration": {
                    "Value": {"Magnitude": _to_ref(sec_val), "Unit": "sec"},
                    "WFSerializationType": "WFQuantityFieldValue",
                },
            },
            "Adjusted Date",
        )

    def time_between_days(self, from_date: Any, to_date: Any) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.gettimebetweendates",
            {
                "WFTimeUntilFromDate": text_with_tokens([from_date]),
                "WFInput": text_with_tokens([to_date]),
                "WFTimeUntilUnit": "Days",
            },
            "Time Between Dates",
        )

    def detect_date(self, input_val: TokenLike) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.detect.date",
            {"WFInput": _to_token(input_val)},
            "Dates",
        )

    def format_date(
        self, date_val: Any, date_style: str = "Medium", time_style: str = "None"
    ) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.format.date",
            {
                "WFDate": text_with_tokens([date_val]),
                "WFDateFormatStyle": date_style,
                "WFTimeFormatStyle": time_style,
            },
            "Formatted Date",
        )

    def url_encode(self, parts: list[Any]) -> ActionOutput:
        return self._emit(
            "is.workflow.actions.urlencode",
            {"WFInput": text_with_tokens(parts), "WFEncodeMode": "Encode"},
            "URL Encoded Text",
        )

    def open_url(self, parts: list[Any]) -> None:
        self._emit(
            "is.workflow.actions.openurl",
            {"WFInput": text_with_tokens(parts)},
            with_uuid=False,
        )

    def alert(
        self, title: list[Any] | str, message: list[Any] | str, cancel: bool = False
    ) -> None:
        params: dict[str, Any] = {
            "WFAlertActionTitle": text_with_tokens(title) if isinstance(title, list) else title,
            "WFAlertActionMessage": (
                text_with_tokens(message) if isinstance(message, list) else message
            ),
            "WFAlertActionCancelButtonShown": cancel,
        }
        self._emit("is.workflow.actions.alert", params, with_uuid=False)

    def exit(self) -> None:
        self._emit("is.workflow.actions.exit", {}, with_uuid=False)

    def _cond(
        self,
        group_id: str,
        mode: int,
        input_val: TokenLike | None = None,
        condition: int | None = None,
        number_value: str | None = None,
    ) -> None:
        params: dict[str, Any] = {
            "GroupingIdentifier": group_id,
            "WFControlFlowMode": mode,
        }
        if mode == FLOW_IF:
            assert input_val is not None and condition is not None
            params["WFCondition"] = condition
            params["WFInput"] = input_val.cond_input()
            if number_value is not None:
                params["WFNumberValue"] = number_value
        self._emit("is.workflow.actions.conditional", params, with_uuid=False)

    def if_block(
        self,
        input_val: TokenLike,
        condition: int,
        then_fn: Callable[[], None],
        else_fn: Callable[[], None] | None = None,
        number_value: str | None = None,
    ) -> None:
        group_id = uid()
        self._cond(group_id, FLOW_IF, input_val, condition, number_value)
        then_fn()
        if else_fn is not None:
            self._cond(group_id, FLOW_ELSE)
            else_fn()
        self._cond(group_id, FLOW_END)

    def if_elif_else(
        self,
        branches: list[tuple[TokenLike, int, str | None, Callable[[], None]]],
        else_fn: Callable[[], None],
    ) -> None:
        """Build nested If / Else-If / Else blocks from a flat list of branches."""
        if not branches:
            else_fn()
            return
        input_val, condition, number_value, then_fn = branches[0]
        self.if_block(
            input_val,
            condition,
            then_fn,
            lambda: self.if_elif_else(branches[1:], else_fn),
            number_value=number_value,
        )

    def snowflake_to_sec(self, id_val: TokenLike) -> ActionOutput:
        div = self.math(id_val, "÷", SNOWFLAKE_DIVISOR)
        add = self.math(div, "+", TWITTER_EPOCH_SEC)
        return self.round_down(add)


def build_shortcut(version: str = "v2") -> dict[str, Any]:
    if version not in ("v1", "v2"):
        raise ValueError(f"Unknown shortcut version: {version}")

    b = ShortcutBuilder()
    is_v2 = version == "v2"

    # 0. Optional Gemini API key (v2 only, populated via WFWorkflowImportQuestions on import)
    api_key_action_idx = 0
    gemini_key: ActionOutput | None = None
    if is_v2:
        api_key_action_idx = len(b.actions)
        gemini_key = b.text([""])

    # 1. Extract Tweet ID from Shortcut Input
    matches = b.match_text([{"Type": "ExtensionInput"}], r"(?<=status/)\d{5,22}")
    tweet_id = b.first_item(matches)

    def invalid_input() -> None:
        b.alert(
            "Not an X Post",
            "Share an X / Twitter post link to check its video age.",
            cancel=False,
        )
        b.exit()

    b.if_block(tweet_id, COND_NO_VALUE, invalid_input)

    # 2. Single ~3 KB JSON request to FxTwitter
    api = b.download_url(["https://api.fxtwitter.com/status/", tweet_id])
    author = b.dict_value(api, "tweet.author.screen_name")
    tweet_text = b.set_var("TweetText", b.dict_value(api, "tweet.text"))

    def build_author_line() -> None:
        b.set_var("AuthorLine", b.text(["\n@", author]))

    b.if_block(author, COND_HAS_VALUE, build_author_line)

    # Safely read community_note (null when absent — avoid dot-traversing .text on null)
    note_obj = b.dict_value(api, "tweet.community_note")

    def build_note() -> None:
        note_text = b.dict_value(note_obj, "text")
        b.set_var("NoteSection", b.text(["\n\n📝 Community Note:\n", note_text]))

    b.if_block(note_obj, COND_HAS_VALUE, build_note)

    # Extract video thumbnail URL (from post, or quoted post if absent)
    vids = b.dict_value(api, "tweet.media.videos")
    first_vid = b.first_item(vids)
    thumb_url = b.set_var("ThumbURL", b.dict_value(first_vid, "thumbnail_url"))
    quote_id = VarRef("QuoteID")

    def check_quoted_video() -> None:
        quote_obj = b.dict_value(api, "tweet.quote")

        def read_quote() -> None:
            qvids = b.dict_value(quote_obj, "media.videos")
            first_qvid = b.first_item(qvids)
            b.set_var("ThumbURL", b.dict_value(first_qvid, "thumbnail_url"))
            b.set_var("QuoteID", b.dict_value(quote_obj, "id"))
            qtext = b.dict_value(quote_obj, "text")
            b.if_block(
                qtext,
                COND_HAS_VALUE,
                lambda: b.set_var("TweetText", qtext),
            )

        b.if_block(quote_obj, COND_HAS_VALUE, read_quote)

    b.if_block(thumb_url, COND_NO_VALUE, check_quoted_video)

    # 3. Extract MediaID directly from ThumbURL (fallback: QuoteID -> TweetID)
    media_matches = b.match_text([thumb_url], r"(?<=_thumb/)\d{15,20}")
    media_id = b.first_item(media_matches)
    target_id = VarRef("TargetID")
    source_label = VarRef("SourceLabel")

    def use_media_id() -> None:
        b.set_var("TargetID", media_id)
        b.set_var("SourceLabel", b.text(["X Video Upload"]))

    def use_quote_id() -> None:
        b.set_var("TargetID", quote_id)
        b.set_var("SourceLabel", b.text(["Quoted Video Post"]))

    def use_post_id() -> None:
        b.set_var("TargetID", tweet_id)
        b.set_var("SourceLabel", b.text(["Post Date (No Video)"]))

    b.if_elif_else(
        [
            (media_id, COND_HAS_VALUE, None, use_media_id),
            (quote_id, COND_HAS_VALUE, None, use_quote_id),
        ],
        use_post_id,
    )

    # 4. Decode Snowflake IDs to Unix seconds + Dates
    vid_sec = b.snowflake_to_sec(target_id)
    post_sec = b.snowflake_to_sec(tweet_id)
    epoch = b.date_specified("January 1, 1970 at 12:00 AM GMT")
    vid_date = b.adjust_date_add_sec(epoch, vid_sec)
    post_date = b.adjust_date_add_sec(epoch, post_sec)

    # 5. Calendar-accurate AgeDays & GapDays via native Get Time Between Dates
    age_days = b.time_between_days(vid_date, {"Type": "CurrentDate"})
    gap_days = b.time_between_days(vid_date, post_date)

    eff_age: TokenLike = age_days
    eff_gap: TokenLike = gap_days

    # 6. Optional Gemini 2.5 Flash + Google Search Grounding web date signal (v2 only)
    # Runs BEFORE BadgeTitle & RecycledNote so Web Search results take priority!
    if is_v2:
        assert gemini_key is not None
        eff_age = b.set_var("EffectiveAgeDays", age_days)
        eff_gap = b.set_var("EffectiveGapDays", gap_days)

        def run_gemini_web_check() -> None:
            def fetch_with_thumb() -> None:
                thumb_img = b.download_url([thumb_url])
                thumb_b64 = b.base64_encode(thumb_img)

                # Escape \, ", and control whitespace so arbitrary tweet text is valid JSON
                esc1 = b.replace_text([tweet_text], "\\", "\\\\")
                esc2 = b.replace_text([esc1], '"', '\\"')
                safe_caption = b.replace_text([esc2], r"[\r\n\t]+", " ", regex=True)

                prompt = (
                    "Identify this video frame and caption, then use Google Search to find "
                    "when this video or event was first posted or seen on the web. "
                    "Reply on ONE line in this exact format: "
                    "YYYY-MM-DD | <short summary under 15 words with source>. "
                    "If only a year is known, use YYYY-01-01. "
                    "If no earlier web appearance is found, reply: "
                    "NONE | No earlier web appearance found. "
                    "Caption: "
                )
                body = b.text(
                    [
                        '{"contents":[{"parts":[{"inline_data":{"mime_type":"image/jpeg","data":"',
                        thumb_b64,
                        '"}},{"text":"',
                        prompt,
                        safe_caption,
                        '"',
                        '}]}],"tools":[{"google_search":{}}],'
                        '"generationConfig":{"temperature":0.1,"maxOutputTokens":300,'
                        '"thinkingConfig":{"thinkingBudget":0}}}',
                    ]
                )
                resp = b.post_json(
                    [GEMINI_ENDPOINT],
                    [
                        ("x-goog-api-key", [gemini_key]),
                        ("Content-Type", ["application/json"]),
                    ],
                    body,
                )
                cands = b.dict_value(resp, "candidates")
                first_cand = b.first_item(cands)
                parts = b.dict_value(first_cand, "content.parts")
                first_part = b.first_item(parts)
                gem_text = b.dict_value(first_part, "text")

                def handle_gem_text() -> None:
                    clean_summary = b.replace_text(
                        [gem_text],
                        r"^(?:\d{4}-\d{2}-\d{2}|NONE)\s*\|\s*",
                        "",
                        regex=True,
                    )
                    b.set_var(
                        "WebSignal",
                        b.text(["\n\n🌐 Web Date Check:\n", clean_summary]),
                    )

                    date_matches = b.match_text([gem_text], r"^\d{4}-\d{2}-\d{2}")
                    date_str = b.first_item(date_matches)

                    def apply_web_date() -> None:
                        # Convert YYYY-MM-DD -> YYYY/MM/DD so NSDataDetector parses it reliably
                        slash_date = b.replace_text([date_str], "-", "/")
                        detected = b.detect_date(slash_date)
                        web_date = b.first_item(detected)

                        def compute_web_days() -> None:
                            web_age = b.time_between_days(web_date, {"Type": "CurrentDate"})
                            web_gap = b.time_between_days(web_date, post_date)

                            b.if_block(
                                web_age,
                                COND_GT,
                                lambda: b.set_var("EffectiveAgeDays", web_age),
                                number_value="-1",
                            )
                            b.set_var("EffectiveGapDays", web_gap)

                        b.if_block(web_date, COND_HAS_VALUE, compute_web_days)

                    b.if_block(date_str, COND_HAS_VALUE, apply_web_date)

                def set_gem_error() -> None:
                    err_msg = b.dict_value(resp, "error.message")
                    b.if_block(
                        err_msg,
                        COND_HAS_VALUE,
                        lambda: b.set_var(
                            "WebSignal", b.text(["\n\n🌐 Web Date Check Error:\n", err_msg])
                        ),
                        lambda: b.set_var(
                            "WebSignal",
                            b.text(["\n\n🌐 Web Date Check: No text returned"]),
                        ),
                    )

                b.if_block(gem_text, COND_HAS_VALUE, handle_gem_text, set_gem_error)

            b.if_block(thumb_url, COND_HAS_VALUE, fetch_with_thumb)

        b.if_block(gemini_key, COND_HAS_VALUE, run_gemini_web_check)

    # 7. Color-coded badge title (based on EffectiveAgeDays: Web Search takes priority)
    def set_badge(parts: list[Any]) -> Callable[[], None]:
        return lambda: b.set_var("BadgeTitle", b.text(parts))  # type: ignore[arg-type]

    def set_aging_badge() -> None:
        mo = b.round_down(b.math(eff_age, "÷", 30))
        b.set_var("BadgeTitle", b.text(["🟡 ", mo, "mo old · Aging"]))

    def set_old_badge() -> None:
        yr = b.round_down(b.math(eff_age, "÷", 365))
        b.set_var("BadgeTitle", b.text(["🔴 ", yr, "y+ old · Old Video"]))

    b.if_elif_else(
        [
            (eff_age, COND_LT, "1", set_badge(["🟢 Today · Seems Fresh..."])),
            (eff_age, COND_LT, "7", set_badge(["🟢 ", eff_age, "d old · Seems Fresh..."])),
            (eff_age, COND_LT, "90", set_badge(["🔵 ", eff_age, "d old · Recent"])),
            (eff_age, COND_LT, "365", set_aging_badge),
        ],
        set_old_badge,
    )

    # 8. Recycled callout if EffectiveGapDays >= 1
    recycled_label = "Recycled video" if is_v2 else "Recycled X video"

    def set_recycled() -> None:
        b.set_var(
            "RecycledNote",
            b.text(["\n🔁 ", recycled_label, " (", eff_gap, "d older than post)"]),
        )

    b.if_block(eff_gap, COND_GT, set_recycled, number_value="0")

    # 9. Format dates & show pure native iOS Alert
    fmt_vid = b.format_date(vid_date)
    fmt_post = b.format_date(post_date)
    base_message: list[Any] = [
        source_label,
        ": ",
        fmt_vid,
        "\nPost Date: ",
        fmt_post,
        VarRef("AuthorLine"),
        VarRef("RecycledNote"),
        VarRef("NoteSection"),
    ]

    if is_v2:
        b.alert([VarRef("BadgeTitle")], base_message + [VarRef("WebSignal")], cancel=False)
    else:
        def show_with_lens() -> None:
            b.alert(
                [VarRef("BadgeTitle")],
                base_message
                + ["\n\nTap OK to reverse-search frame for re-uploads, or Cancel to close."],
                cancel=True,
            )
            encoded = b.url_encode([thumb_url])
            b.open_url(
                [
                    "https://lens.google.com/uploadbyurl?url=",
                    encoded,
                    "&q=when+was+this+video+originally+posted",
                ]
            )

        def show_without_lens() -> None:
            b.alert([VarRef("BadgeTitle")], base_message, cancel=False)

        b.if_block(thumb_url, COND_HAS_VALUE, show_with_lens, show_without_lens)

    b.exit()

    import_questions = (
        [
            {
                "ActionIndex": api_key_action_idx,
                "Category": "Parameter",
                "DefaultValue": "",
                "ParameterKey": "WFTextActionText",
                "Text": (
                    "Enter your free Google AI Studio Gemini API key "
                    "(optional — leave blank to skip web date check):"
                ),
            }
        ]
        if is_v2
        else []
    )

    return {
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowIcon": {
            "WFWorkflowIconStartColor": 4282601983,
            "WFWorkflowIconGlyphNumber": 59761,
        },
        "WFWorkflowClientVersion": "2605.0.5",
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowHasOutputFallback": False,
        "WFWorkflowActions": b.actions,
        "WFWorkflowInputContentItemClasses": [
            "WFURLContentItem",
            "WFStringContentItem",
            "WFSafariWebPageContentItem",
        ],
        "WFWorkflowImportQuestions": import_questions,
        "WFWorkflowTypes": [
            "ActionExtension",
            "NCWidget",
        ],
        "WFWorkflowHasShortcutInputVariables": True,
    }


def _walk_refs(obj: Any) -> list[str]:
    """Collect all OutputUUID references inside a parameter value."""
    refs: list[str] = []
    if isinstance(obj, dict):
        if obj.get("Type") == "ActionOutput" and "OutputUUID" in obj:
            refs.append(obj["OutputUUID"])
        for v in obj.values():
            refs.extend(_walk_refs(v))
    elif isinstance(obj, list):
        for v in obj:
            refs.extend(_walk_refs(v))
    return refs


def _validate_token_strings(obj: Any) -> None:
    """Verify UTF-16 attachment ranges match \uFFFC placeholders."""
    if isinstance(obj, dict):
        if obj.get("WFSerializationType") == "WFTextTokenString":
            val = obj["Value"]
            utf16_bytes = val["string"].encode("utf-16-le")
            utf16_units = len(utf16_bytes) // 2
            utf16_chars = [
                utf16_bytes[i : i + 2].decode("utf-16-le", errors="replace")
                for i in range(0, utf16_units * 2, 2)
            ]
            for rng_key in val.get("attachmentsByRange", {}):
                m = re.fullmatch(r"\{(\d+), 1\}", rng_key)
                if not m:
                    raise ValueError(f"Invalid attachment range key: {rng_key}")
                pos = int(m.group(1))
                if pos >= utf16_units or utf16_chars[pos] != "\uFFFC":
                    raise ValueError(
                        f"Attachment range {rng_key} does not point to U+FFFC in {val['string']!r}"
                    )
        for v in obj.values():
            _validate_token_strings(v)
    elif isinstance(obj, list):
        for v in obj:
            _validate_token_strings(v)


def validate_shortcut(shortcut: dict[str, Any]) -> None:
    """Validate control-flow balance, OutputUUID ordering, UTF-16 ranges, and import questions."""
    actions = shortcut["WFWorkflowActions"]
    seen_uuids: set[str] = set()
    cf_stack: list[tuple[str, int]] = []

    for idx, action in enumerate(actions):
        params = action["WFWorkflowActionParameters"]
        for ref_uuid in _walk_refs(params):
            if ref_uuid not in seen_uuids:
                raise ValueError(
                    f"Action {idx} ({action['WFWorkflowActionIdentifier']}) references "
                    f"undefined or forward OutputUUID {ref_uuid}"
                )
        _validate_token_strings(params)

        if "UUID" in params:
            action_uuid = params["UUID"]
            if action_uuid in seen_uuids:
                raise ValueError(f"Duplicate action UUID: {action_uuid}")
            seen_uuids.add(action_uuid)

        if "WFControlFlowMode" in params:
            gid = params["GroupingIdentifier"]
            mode = params["WFControlFlowMode"]
            if mode == FLOW_IF:
                cf_stack.append((gid, FLOW_IF))
            elif mode == FLOW_ELSE:
                if not cf_stack or cf_stack[-1] != (gid, FLOW_IF):
                    raise ValueError(f"Mismatched Else at action {idx} for group {gid}")
                cf_stack[-1] = (gid, FLOW_ELSE)
            elif mode == FLOW_END:
                if not cf_stack or cf_stack[-1][0] != gid:
                    raise ValueError(f"Mismatched End If at action {idx} for group {gid}")
                cf_stack.pop()

    if cf_stack:
        raise ValueError(f"Unclosed control-flow groups: {cf_stack}")

    for q in shortcut.get("WFWorkflowImportQuestions", []):
        a_idx = q["ActionIndex"]
        if not (0 <= a_idx < len(actions)):
            raise ValueError(f"ImportQuestion ActionIndex {a_idx} out of range")
        if q["ParameterKey"] not in actions[a_idx]["WFWorkflowActionParameters"]:
            raise ValueError(
                f"ImportQuestion ParameterKey {q['ParameterKey']!r} missing from action {a_idx}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build and optionally sign Video Age.shortcut.")
    parser.add_argument(
        "--version",
        default="all",
        choices=["v1", "v2", "all"],
        help="Which shortcut version(s) to build (default: all -> shortcut/v1 and shortcut/v2).",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Build and validate the shortcut without writing any files.",
    )
    parser.add_argument(
        "--sign",
        action="store_true",
        help="Sign the generated shortcut(s) using /usr/bin/shortcuts sign.",
    )
    parser.add_argument(
        "--sign-mode",
        default="people-who-know-me",
        choices=["people-who-know-me", "anyone"],
        help="Signing mode passed to `shortcuts sign --mode` (default: people-who-know-me).",
    )
    args = parser.parse_args()

    versions = ["v1", "v2"] if args.version == "all" else [args.version]
    root_dir = Path(__file__).resolve().parent

    shortcuts_bin = shutil.which("shortcuts") if args.sign and not args.validate_only else None
    if args.sign and not args.validate_only and not shortcuts_bin:
        raise SystemExit("Error: `shortcuts` CLI not found on PATH; cannot sign.")

    for ver in versions:
        shortcut = build_shortcut(ver)
        validate_shortcut(shortcut)
        action_count = len(shortcut["WFWorkflowActions"])

        if args.validate_only:
            print(f"[{ver}] Validated OK ({action_count} actions)")
            continue

        ver_dir = root_dir / ver
        ver_dir.mkdir(parents=True, exist_ok=True)
        unsigned_path = ver_dir / "Video Age (Unsigned).shortcut"
        with unsigned_path.open("wb") as f:
            plistlib.dump(shortcut, f, fmt=plistlib.FMT_BINARY)
        print(f"[{ver}] Wrote {unsigned_path} ({action_count} actions)")

        if args.sign:
            assert shortcuts_bin is not None
            signed_path = ver_dir / "Video Age.shortcut"
            subprocess.run(
                [
                    shortcuts_bin,
                    "sign",
                    "--mode",
                    args.sign_mode,
                    "--input",
                    str(unsigned_path),
                    "--output",
                    str(signed_path),
                ],
                check=True,
            )
            print(f"[{ver}] Signed {signed_path} (mode={args.sign_mode})")


if __name__ == "__main__":
    main()
