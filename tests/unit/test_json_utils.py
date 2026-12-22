"""
Unit tests for JSON utilities module

Tests LLM response parsing, markdown cleanup, and JSON validation:
- remove_thinking_content for various LLM thinking tags
- clean_markdown_blocks for code block removal
- clean_control_characters for sanitization
- extract_json_content for boundary detection
- fix_common_json_errors for auto-repair
- safe_parse_llm_json for end-to-end parsing
- validate_json_structure for schema validation
- detect_llm_provider for model name detection
"""
import json
import sys

import pytest

from astrbot_plugin_self_learning.utils.json_utils import (
    remove_thinking_content,
    extract_thinking_content,
    clean_markdown_blocks,
    clean_control_characters,
    extract_json_content,
    fix_common_json_errors,
    clean_llm_json_response,
    safe_parse_llm_json,
    validate_json_structure,
    detect_llm_provider,
    LLMProvider,
    _convert_single_quotes,
)
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PARENT = PACKAGE_ROOT.parent
if str(PARENT) not in sys.path:
    sys.path.insert(0, str(PARENT))


@pytest.mark.unit
@pytest.mark.utils
class TestRemoveThinkingContent:
    """Test removal of LLM thinking tags."""

    def test_empty_input(self):
        """Test empty input returns as-is."""
        assert remove_thinking_content("") == ""
        assert remove_thinking_content(None) is None

    def test_remove_thinking_tags(self):
        """Test removal of <thinking> tags."""
        text = "<thinking>Internal reasoning</thinking>Final answer"
        result = remove_thinking_content(text)
        assert "Internal reasoning" not in result
        assert "Final answer" in result

    def test_remove_thought_tags(self):
        """Test removal of <thought> tags."""
        text = "<thought>Analysis here</thought>Result"
        result = remove_thinking_content(text)
        assert "Analysis here" not in result
        assert "Result" in result

    def test_remove_reasoning_tags(self):
        """Test removal of <reasoning> tags."""
        text = "<reasoning>Step 1, Step 2</reasoning>Output"
        result = remove_thinking_content(text)
        assert "Step 1" not in result
        assert "Output" in result

    def test_remove_think_tags(self):
        """Test removal of <think> tags."""
        text = "<think>Hmm let me think</think>Answer is 42"
        result = remove_thinking_content(text)
        assert "Hmm let me think" not in result
        assert "Answer is 42" in result

    def test_remove_chinese_thinking_tags(self):
        """Test removal of Chinese thinking tags."""
        text = "<思考>这是思考过程</思考>最终结果"
        result = remove_thinking_content(text)
        assert "这是思考过程" not in result
        assert "最终结果" in result

    def test_multiline_thinking_content(self):
        """Test removal of multiline thinking content."""
        text = "<thinking>\nLine 1\nLine 2\nLine 3\n</thinking>Final"
        result = remove_thinking_content(text)
        assert "Line 1" not in result
        assert "Final" in result

    def test_text_without_thinking_tags(self):
        """Test text without thinking tags is unchanged."""
        text = "Just a regular response without any tags"
        result = remove_thinking_content(text)
        assert result == text


@pytest.mark.unit
@pytest.mark.utils
class TestExtractThinkingContent:
    """Test extraction and separation of thinking content."""

    def test_extract_thinking(self):
        """Test extracting thinking content."""
        text = "<thinking>My thoughts</thinking>Answer"
        cleaned, thoughts = extract_thinking_content(text)

        assert "Answer" in cleaned
        assert len(thoughts) >= 1

    def test_no_thinking_content(self):
        """Test text without thinking content."""
        text = "Plain text response"
        cleaned, thoughts = extract_thinking_content(text)

        assert cleaned == "Plain text response"
        assert thoughts == []

    def test_empty_input(self):
        """Test empty input."""
        cleaned, thoughts = extract_thinking_content("")
        assert cleaned == ""
        assert thoughts == []


@pytest.mark.unit
@pytest.mark.utils
class TestCleanMarkdownBlocks:
    """Test markdown code block cleaning."""

    def test_clean_json_code_block(self):
        """Test cleaning ```json code block."""
        text = '```json\n{"key": "value"}\n```'
        result = clean_markdown_blocks(text)
        assert result == '{"key": "value"}'

    def test_clean_plain_code_block(self):
        """Test cleaning plain ``` code block."""
        text = '```\n{"key": "value"}\n```'
        result = clean_markdown_blocks(text)
        assert result == '{"key": "value"}'

    def test_no_code_blocks(self):
        """Test text without code blocks is unchanged."""
        text = '{"key": "value"}'
        result = clean_markdown_blocks(text)
        assert result == text

    def test_empty_input(self):
        """Test empty input returns as-is."""
        assert clean_markdown_blocks("") == ""
        assert clean_markdown_blocks(None) is None


@pytest.mark.unit
@pytest.mark.utils
class TestCleanControlCharacters:
    """Test control character cleaning."""

    def test_remove_null_bytes(self):
        """Test removal of null bytes."""
        text = "hello\x00world"
        result = clean_control_characters(text)
        assert result == "helloworld"

    def test_preserve_tabs_and_newlines(self):
        """Test preservation of tabs and newlines."""
        text = "hello\tworld\nfoo"
        result = clean_control_characters(text)
        assert result == text

    def test_empty_input(self):
        """Test empty input."""
        assert clean_control_characters("") == ""
        assert clean_control_characters(None) is None


@pytest.mark.unit
@pytest.mark.utils
class TestExtractJsonContent:
    """Test JSON content extraction from mixed text."""

    def test_extract_json_object(self):
        """Test extracting JSON object from text."""
        text = 'Some text {"key": "value"} more text'
        result = extract_json_content(text)
        assert result == '{"key": "value"}'

    def test_extract_json_array(self):
        """Test extracting JSON array from text."""
        text = 'Prefix [1, 2, 3] suffix'
        result = extract_json_content(text)
        assert result == '[1, 2, 3]'

    def test_no_json_content(self):
        """Test text without JSON returns original."""
        text = "no json here"
        result = extract_json_content(text)
        assert result == text

    def test_nested_json(self):
        """Test extracting nested JSON object."""
        text = '{"outer": {"inner": "value"}}'
        result = extract_json_content(text)
        assert result == text

    def test_empty_input(self):
        """Test empty input."""
        assert extract_json_content("") == ""


@pytest.mark.unit
@pytest.mark.utils
class TestFixCommonJsonErrors:
    """Test JSON error auto-repair."""

    def test_fix_trailing_comma_object(self):
        """Test fixing trailing comma in object."""
        text = '{"key": "value",}'
        result = fix_common_json_errors(text)
        assert result == '{"key": "value"}'

    def test_fix_trailing_comma_array(self):
        """Test fixing trailing comma in array."""
        text = '[1, 2, 3,]'
        result = fix_common_json_errors(text)
        assert result == '[1, 2, 3]'

    def test_fix_python_true_false(self):
        """Test fixing Python True/False/None to JSON equivalents."""
        text = '{"flag": True, "empty": None, "off": False}'
        result = fix_common_json_errors(text)
        assert ": true" in result
        assert ": null" in result
        assert ": false" in result

    def test_fix_nan_value(self):
        """Test fixing NaN to null."""
        text = '{"score": nan}'
        result = fix_common_json_errors(text)
        assert ": null" in result

    def test_empty_input(self):
        """Test empty input."""
        assert fix_common_json_errors("") == ""


@pytest.mark.unit
@pytest.mark.utils
class TestSafeParseLlmJson:
    """Test end-to-end safe JSON parsing."""

    def test_parse_clean_json(self):
        """Test parsing clean JSON."""
        result = safe_parse_llm_json('{"key": "value"}')
        assert result == {"key": "value"}

    def test_parse_json_in_markdown(self):
        """Test parsing JSON wrapped in markdown code block."""
        text = '```json\n{"key": "value"}\n```'
        result = safe_parse_llm_json(text)
        assert result == {"key": "value"}

    def test_parse_json_with_thinking_tags(self):
        """Test parsing JSON with thinking tags."""
        text = '<thinking>Analysis</thinking>{"result": 42}'
        result = safe_parse_llm_json(text)
        assert result == {"result": 42}

    def test_parse_json_with_trailing_comma(self):
        """Test parsing JSON with trailing comma."""
        text = '{"key": "value",}'
        result = safe_parse_llm_json(text)
        assert result == {"key": "value"}

    def test_parse_invalid_json_returns_fallback(self):
        """Test invalid JSON returns fallback result."""
        result = safe_parse_llm_json("not json at all", fallback_result={"default": True})
        assert result == {"default": True}

    def test_parse_empty_input(self):
        """Test empty input returns fallback."""
        result = safe_parse_llm_json("", fallback_result=None)
        assert result is None

    def test_parse_json_array(self):
        """Test parsing JSON array."""
        result = safe_parse_llm_json('[1, 2, 3]')
        assert result == [1, 2, 3]

    def test_parse_with_single_quotes(self):
        """Test parsing JSON with single quotes."""
        text = "{'key': 'value'}"
        result = safe_parse_llm_json(text)
        assert result == {"key": "value"}

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ('[{"word": "first"}]', [{"word": "first"}]),
            (
                'Results: [{"word": "first"}, {"word": "second"}] [end]',
                [{"word": "first"}, {"word": "second"}],
            ),
            ('```json\n[{"word": "first"}]\n```', [{"word": "first"}]),
            (
                '[note] {"items": [{"word": "first"}]} [end]',
                {"items": [{"word": "first"}]},
            ),
            ('[123] {"word": "first"} [end]', {"word": "first"}),
        ],
    )
    def test_preserve_array_boundary_in_llm_response(self, text, expected):
        assert safe_parse_llm_json(text) == expected

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ('["{"] {"word": "first"} [end]', {"word": "first"}),
            ('["{}"] [{"word": "first"}]', [{"word": "first"}]),
            ('Result {draft marker}: [{"word": "first"}]', [{"word": "first"}]),
            ('[123] text ["{}", {"word": "first"}] [end]', ["{}", {"word": "first"}]),
            (r'[{"word": "escaped \" and []{}"}]', [{"word": 'escaped " and []{}'}]),
            ('["{"]', ["{"]),
            ('[[{"word": "first"}]]', [[{"word": "first"}]]),
            (
                '[{"word": "comma,]"}, {"word": "flag: True"}]',
                [{"word": "comma,]"}, {"word": "flag: True"}],
            ),
            (
                '{"word": "comma,}", "note": "value: NULL"}',
                {"word": "comma,}", "note": "value: NULL"},
            ),
            ('{"score": NaN}', {"score": None}),
        ],
    )
    def test_parse_json_without_treating_strings_as_syntax(self, text, expected):
        assert safe_parse_llm_json(text) == expected

    def test_keep_valid_json_unchanged_in_cleanup(self):
        text = '[{"word": "comma,]"}, {"word": "flag: True"}]'
        assert clean_llm_json_response(f"```json\n{text}\n```") == text

    def test_ignore_thinking_json_but_preserve_thinking_tags_inside_values(self):
        values = [{"raw_content": '引用 <think>思考</think> [thought]推演[/thought],]\x7f'}]
        text = json.dumps(values, ensure_ascii=False)
        response = f'<THINK>{{"example": 1}}</THINK>\n结果：\n```json\n{text}\n```'
        assert clean_llm_json_response(response) == text
        assert safe_parse_llm_json(response) == values
        assert safe_parse_llm_json(response, remove_thinking=False) == {"example": 1}

    @pytest.mark.parametrize("tag", ["thinking", "thought"])
    def test_skip_bracketed_thinking_blocks_before_json(self, tag):
        text = f'[123] [{tag}]{{"example": 1}}[/{tag}] [{{"word": "real"}}]'
        assert safe_parse_llm_json(text) == [{"word": "real"}]
        assert safe_parse_llm_json(text, remove_thinking=False) == {"example": 1}

    def test_quoted_thinking_tag_cannot_hide_later_json(self):
        text = '["<think>"] [{"word": "first"}] </think>'
        assert safe_parse_llm_json(text) == [{"word": "first"}]

    @pytest.mark.parametrize(
        "text",
        [
            '<think>分析</think> "原文 {} <think>引用</think>"',
            '"原文 {} <think>引用</think>" <think>备注</think>',
            "'原文 {} <think>引用</think>'",
        ],
    )
    def test_preserve_complete_scalar_string(self, text):
        assert safe_parse_llm_json(text) == "原文 {} <think>引用</think>"

    def test_strict_parsing_does_not_promote_braces_from_malformed_scalar_string(self):
        text = '"line one\nline two with {}"'
        assert safe_parse_llm_json(text) == "line one\nline two with {}"
        assert safe_parse_llm_json(text, auto_fix=False) is None

    @pytest.mark.parametrize("auto_fix", [True, False])
    def test_skip_complete_multiline_quotation_before_later_result(self, auto_fix):
        result = '[{"word":"real"}]'
        response = f'Example "line one\nline two with {{}}".\nResult: {result}'
        assert safe_parse_llm_json(response, auto_fix=auto_fix) == [{"word": "real"}]
        assert extract_json_content(response) == result

    @pytest.mark.parametrize("auto_fix", [True, False])
    def test_unclosed_scalar_string_does_not_yield_braces(self, auto_fix):
        text = '"line one\nline two with {}'
        assert safe_parse_llm_json(text, auto_fix=auto_fix) is None
        assert extract_json_content(text) == text
        response = f'```json\n{text}\n```\n\n```json\n[{{"word":"real"}}]\n```'
        assert safe_parse_llm_json(response, auto_fix=auto_fix) == [{"word": "real"}]

    def test_quoted_prefix_does_not_hide_later_container(self):
        text = '"example {}" [{"word": "real"}]'
        assert safe_parse_llm_json(text) == [{"word": "real"}]
        assert extract_json_content(text) == '[{"word": "real"}]'
        assert extract_json_content('"standalone {}"') == '"standalone {}"'

    @pytest.mark.parametrize(
        "prefix",
        [
            '说明 "这里有 {}"：',
            '"example {}":',
            "例如“样例 {}”再看结果：",
            r"Model's note: 'don\'t emit {}'; result:",
            'Unmatched quote " on the previous line:',
        ],
    )
    def test_ignore_braces_in_quoted_prose_before_json(self, prefix):
        result = '[{"word":"real"}]'
        text = f'{prefix}\n```json\n{result}\n```'
        assert extract_json_content(text) == result
        assert clean_llm_json_response(text) == result
        assert safe_parse_llm_json(text, auto_fix=False) == [{"word": "real"}]

    def test_stray_quote_does_not_consume_inline_json(self):
        text = 'Unmatched quote " before the result: [{"word":"real"}]'
        assert safe_parse_llm_json(text) == [{"word": "real"}]

    @pytest.mark.parametrize("key", [" spaced key", "?", ""])
    def test_stray_multiline_quote_does_not_consume_a_json_key(self, key):
        result = json.dumps([{key: True}])
        text = f'Stray quote " on the previous line\nResult: {result}'
        assert safe_parse_llm_json(text, auto_fix=False) == [{key: True}]
        assert extract_json_content(text) == result

    def test_thinking_tags_quoted_in_prose_do_not_hide_the_result(self):
        text = '引文："<think>"\n[{"word":"real"}]\n引文："</think>"'
        assert safe_parse_llm_json(text) == [{"word": "real"}]

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ('```json [{"word":"first"}]\n```', [{"word": "first"}]),
            ('```true```', True),
            ('```JSON\n"原文 {}"\n``` <think>备注</think>', '原文 {}'),
        ],
    )
    def test_parse_inline_fences_and_trailing_thinking(self, text, expected):
        assert safe_parse_llm_json(text, auto_fix=False) == expected

    @pytest.mark.parametrize("quote", ['"', "'"])
    def test_preserve_raw_controls_and_markdown_inside_repaired_strings(self, quote):
        source = "before\x7fafter\x00\n```json\n[not a separate result]\n```\nsecond\tline"
        text = f'```json\n[{{"raw_content":{quote}{source}{quote}}},]\n```'
        expected = [{"raw_content": source}]
        assert safe_parse_llm_json(text) == expected
        assert json.loads(clean_llm_json_response(text)) == expected
        assert safe_parse_llm_json(text, auto_fix=False) is None

    @pytest.mark.parametrize(
        "text", ['[{"word":"first"},]', "[{'word':'first'}]", '[{"word":NaN}]']
    )
    def test_auto_fix_false_rejects_malformed_candidates_but_keeps_scanning(self, text):
        assert safe_parse_llm_json(text, fallback_result="fallback", auto_fix=False) == "fallback"
        assert safe_parse_llm_json(f'{text} [{{"word": "last"}}]', auto_fix=False) == [{"word": "last"}]

    def test_repair_constants_and_escaped_apostrophes_in_array(self):
        text = r"""[{'word': 'don\'t edit,]', 'signals': [True, False, None, NaN, -Infinity,],},]"""
        expected = [{"word": "don't edit,]", "signals": [True, False, None, None, None]}]
        assert safe_parse_llm_json(text) == expected
        assert json.loads(clean_llm_json_response(text)) == expected

    def test_parse_valid_json_null_does_not_return_fallback(self):
        assert safe_parse_llm_json('null', fallback_result="fallback") is None

    def test_oversize_number_in_unrelated_array_does_not_hide_object(self):
        previous_limit = sys.get_int_max_str_digits()
        try:
            sys.set_int_max_str_digits(sys.int_info.str_digits_check_threshold)
            number = "9" * (sys.get_int_max_str_digits() + 1)
            assert safe_parse_llm_json(f'[{number}] {{"word": "first"}}') == {"word": "first"}
        finally:
            sys.set_int_max_str_digits(previous_limit)

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            (
                'Result: {"items": [{"word": "first"}], "flag": True} [end]',
                {"items": [{"word": "first"}], "flag": True},
            ),
            (
                '[note] [{"word": "comma,]"}, {"word": "flag: True"},] [end]',
                [{"word": "comma,]"}, {"word": "flag: True"}],
            ),
            (
                "[{'word': 'comma,]'}, {'word': 'flag: True'}]",
                [{"word": "comma,]"}, {"word": "flag: True"}],
            ),
        ],
    )
    def test_repair_whole_container_instead_of_using_an_inner_value(self, text, expected):
        assert safe_parse_llm_json(text) == expected

    @pytest.mark.parametrize(
        "text",
        ['[{"word": "first"}, {"word": INVALID}]', '[{"word": "first"}, INVALID]'],
    )
    def test_unrepairable_container_is_not_reduced_to_first_element(self, text):
        assert safe_parse_llm_json(text) is None

    @pytest.mark.parametrize(
        "text",
        ['[{"word": "first"}, {"word":', '{"nested": [{"word": "first"}]'],
    )
    def test_truncated_container_is_not_reduced_to_a_child(self, text):
        assert safe_parse_llm_json(text) is None

    @pytest.mark.parametrize("auto_fix", [True, False])
    @pytest.mark.parametrize(
        "text", ['{"flag": True, "items":[{"word":"first"}]', "{'items':[{\"word\":\"first\"}]"]
    )
    def test_truncated_container_with_repairable_token_does_not_yield_child(self, text, auto_fix):
        assert safe_parse_llm_json(text, auto_fix=auto_fix) is None
        assert safe_parse_llm_json(f'{text} [{{"word":"real"}}]', auto_fix=auto_fix) == [{"word": "real"}]

    @pytest.mark.parametrize("auto_fix", [True, False])
    @pytest.mark.parametrize(
        "text",
        [
            '[{"word":"first"}, INVALID, {"word":"second"}',
            '[{"word":"first"}, {"word":"unfinished {}',
        ],
    )
    def test_corrupt_truncated_container_does_not_yield_child(self, text, auto_fix):
        assert safe_parse_llm_json(text, auto_fix=auto_fix) is None
        response = f'{text}\nResult: [{{"word":"real"}}]'
        assert safe_parse_llm_json(response, auto_fix=auto_fix) == [{"word": "real"}]

    @pytest.mark.parametrize("auto_fix", [True, False])
    @pytest.mark.parametrize(
        "text",
        [
            '[{"word":"partial"}, NaN',
            '[Infinity, {"word":"partial"}',
            '[错误, {"word":"partial"}',
            r'[{"word":"partial", "source":"invalid \q and {}"}',
            '[{"word":"partial", "source":"line one\nline two with {}"}',
            '[{"word":"partial"}, 01, {"word":"also partial"}',
            '[{"word":"partial"}, 1e+, {"word":"also partial"}',
            '[{"word":"partial"}, 1/2, {"word":"also partial"}',
        ],
    )
    def test_resume_after_corrupt_truncated_array(self, text, auto_fix):
        assert safe_parse_llm_json(text, auto_fix=auto_fix) is None
        response = f'{text}\nResult: [{{"word":"real"}}]'
        assert safe_parse_llm_json(response, auto_fix=auto_fix) == [{"word": "real"}]

    @pytest.mark.parametrize("auto_fix", [True, False])
    @pytest.mark.parametrize(
        "source", ["line one\nline two with {}", r"invalid \q and {}", "unfinished {}"]
    )
    @pytest.mark.parametrize("fence", ["```json", "```"])
    def test_unclosed_string_allows_separate_fenced_result(self, auto_fix, source, fence):
        text = f'[{{"word":"partial", "source":"{source}'
        assert safe_parse_llm_json(text, auto_fix=auto_fix) is None
        response = f'{fence}\n{text}\n```\n\n{fence}\n[{{"word":"real"}}]\n```'
        assert safe_parse_llm_json(response, auto_fix=auto_fix) == [{"word": "real"}]

    @pytest.mark.parametrize("auto_fix", [True, False])
    def test_braces_inside_unclosed_multiline_string_are_not_a_restart(self, auto_fix):
        text = '[{"source":"line one\nline two contains{"word":"partial"} but does not close'
        assert safe_parse_llm_json(text, auto_fix=auto_fix) is None

    @pytest.mark.parametrize("auto_fix", [True, False])
    def test_fence_inside_unclosed_container_does_not_expose_inner_result(self, auto_fix):
        text = '[{"word":"partial",\n```json\n[{"word":"embedded"}]\n```\n'
        assert safe_parse_llm_json(text, auto_fix=auto_fix) is None

    @pytest.mark.parametrize("auto_fix", [True, False])
    def test_oversize_integer_in_truncated_array_does_not_yield_a_child(self, auto_fix):
        previous_limit = sys.get_int_max_str_digits()
        try:
            sys.set_int_max_str_digits(sys.int_info.str_digits_check_threshold)
            number = "9" * (sys.get_int_max_str_digits() + 1)
            text = f'[{number}, {{"word":"partial"}}'
            assert safe_parse_llm_json(text, auto_fix=auto_fix) is None
            response = f'{text}\nResult: [{{"word":"real"}}]'
            assert safe_parse_llm_json(response, auto_fix=auto_fix) == [{"word": "real"}]
        finally:
            sys.set_int_max_str_digits(previous_limit)

    @pytest.mark.parametrize("auto_fix", [True, False])
    def test_mismatched_container_does_not_yield_a_child(self, auto_fix):
        text = '{"bad":, "inner": {"word":"partial"}]'
        response = f'{text} [{{"word":"real"}}]'
        assert safe_parse_llm_json(text, auto_fix=auto_fix) is None
        assert safe_parse_llm_json(response, auto_fix=auto_fix) == [{"word": "real"}]

    def test_unmatched_prose_bracket_does_not_hide_later_result(self):
        response = '[未闭合的说明\n结果: [{"word": "first"}]'
        assert safe_parse_llm_json(response) == [{"word": "first"}]

    @pytest.mark.parametrize("prose", ["[未闭合的说明\n", "[note, incomplete prose\n"])
    def test_many_unmatched_prose_brackets_do_not_hide_later_result(self, prose):
        response = prose * 2000 + '结果: [{"word": "first"}]'
        assert safe_parse_llm_json(response) == [{"word": "first"}]

    def test_parse_nested_json(self):
        """Test parsing nested JSON structure."""
        text = '{"outer": {"inner": [1, 2, 3]}, "flag": true}'
        result = safe_parse_llm_json(text)
        assert result["outer"]["inner"] == [1, 2, 3]
        assert result["flag"] is True


@pytest.mark.unit
@pytest.mark.utils
class TestValidateJsonStructure:
    """Test JSON structure validation."""

    def test_valid_with_required_fields(self):
        """Test validation with all required fields present."""
        data = {"name": "Alice", "age": 30}
        valid, msg = validate_json_structure(
            data, required_fields=["name", "age"]
        )
        assert valid is True
        assert msg == ""

    def test_missing_required_fields(self):
        """Test validation with missing required fields."""
        data = {"name": "Alice"}
        valid, msg = validate_json_structure(
            data, required_fields=["name", "age"]
        )
        assert valid is False
        assert "age" in msg

    def test_none_data(self):
        """Test validation with None data."""
        valid, msg = validate_json_structure(None)
        assert valid is False

    def test_type_check_success(self):
        """Test validation with correct expected type."""
        valid, msg = validate_json_structure(
            {"key": "value"}, expected_type=dict
        )
        assert valid is True

    def test_type_check_failure(self):
        """Test validation with incorrect expected type."""
        valid, msg = validate_json_structure(
            [1, 2, 3], expected_type=dict
        )
        assert valid is False
        assert "dict" in msg


@pytest.mark.unit
@pytest.mark.utils
class TestDetectLlmProvider:
    """Test LLM provider detection from model names."""

    def test_detect_deepseek(self):
        """Test detecting DeepSeek provider."""
        assert detect_llm_provider("deepseek-chat") == LLMProvider.DEEPSEEK
        assert detect_llm_provider("deepseek-reasoner") == LLMProvider.DEEPSEEK

    def test_detect_anthropic(self):
        """Test detecting Anthropic provider."""
        assert detect_llm_provider("claude-3-opus") == LLMProvider.ANTHROPIC
        assert detect_llm_provider("claude-3.5-sonnet") == LLMProvider.ANTHROPIC

    def test_detect_openai(self):
        """Test detecting OpenAI provider."""
        assert detect_llm_provider("gpt-4") == LLMProvider.OPENAI
        assert detect_llm_provider("gpt-4o-mini") == LLMProvider.OPENAI

    def test_detect_unknown(self):
        """Test detecting unknown provider."""
        assert detect_llm_provider("some-custom-model") == LLMProvider.GENERIC

    def test_detect_empty_input(self):
        """Test detecting from empty input."""
        assert detect_llm_provider("") == LLMProvider.GENERIC
        assert detect_llm_provider(None) == LLMProvider.GENERIC


@pytest.mark.unit
@pytest.mark.utils
class TestConvertSingleQuotes:
    """Test single-to-double quote conversion."""

    def test_basic_conversion(self):
        """Test basic single quote to double quote conversion."""
        result = _convert_single_quotes("{'key': 'value'}")
        assert result == '{"key": "value"}'

    def test_already_double_quotes(self):
        """Test text with double quotes is unchanged."""
        text = '{"key": "value"}'
        result = _convert_single_quotes(text)
        assert result == text

    def test_empty_input(self):
        """Test empty input."""
        assert _convert_single_quotes("") == ""
        assert _convert_single_quotes(None) is None
