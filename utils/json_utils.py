"""
JSON解析工具 - 处理LLM返回结果的markdown清理和格式化
支持多种主流LLM模型的返回格式处理，包括思考型模型
"""
import json
import re
from typing import Any, NamedTuple, NoReturn, Optional, List, Tuple
from enum import Enum

from astrbot.api import logger


class LLMProvider(Enum):
    """LLM提供商枚举"""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    DEEPSEEK = "deepseek"
    GENERIC = "generic"


class ThinkingTagPattern:
    """思考标签模式配置"""

    # 各种思考型模型的标签模式
    PATTERNS = [
        # DeepSeek-Reasoner 思考标签
        (r'<thinking>.*?</thinking>', re.DOTALL | re.IGNORECASE),
        (r'<思考>.*?</思考>', re.DOTALL),

        # Claude 思考标签
        (r'<thought>.*?</thought>', re.DOTALL | re.IGNORECASE),
        (r'<reasoning>.*?</reasoning>', re.DOTALL | re.IGNORECASE),

        # 通用思考模式标签
        (r'<think>.*?</think>', re.DOTALL | re.IGNORECASE),
        (r'\[thinking\].*?\[/thinking\]', re.DOTALL | re.IGNORECASE),
        (r'\[thought\].*?\[/thought\]', re.DOTALL | re.IGNORECASE),

        # 其他可能的思考内容格式
        (r'【思考过程】.*?【/思考过程】', re.DOTALL),
        (r'---思考开始---.*?---思考结束---', re.DOTALL),
    ]


def remove_thinking_content(text: str) -> str:
    """
    移除LLM返回中的思考内容标签

    支持多种思考型模型的标签格式：
    - DeepSeek-Reasoner: <thinking>...</thinking>
    - Claude: <thought>...</thought>, <reasoning>...</reasoning>
    - 通用格式: <think>...</think>, [thinking]...[/thinking]

    Args:
        text: 包含可能的思考内容的文本

    Returns:
        移除思考内容后的文本
    """
    if not text:
        return text

    cleaned_text = text

    for pattern, flags in ThinkingTagPattern.PATTERNS:
        try:
            cleaned_text = re.sub(pattern, '', cleaned_text, flags=flags)
        except re.error as e:
            logger.warning(f"移除思考标签时正则表达式错误: {pattern}, {e}")
            continue

    # 清理移除后可能产生的多余空白
    cleaned_text = re.sub(r'\n{3,}', '\n\n', cleaned_text)
    cleaned_text = cleaned_text.strip()

    return cleaned_text


def extract_thinking_content(text: str) -> Tuple[str, List[str]]:
    """
    提取并返回思考内容和清理后的文本

    Args:
        text: 原始文本

    Returns:
        (清理后的文本, 提取的思考内容列表)
    """
    if not text:
        return text, []

    thinking_contents = []
    cleaned_text = text

    for pattern, flags in ThinkingTagPattern.PATTERNS:
        try:
            matches = re.findall(pattern, cleaned_text, flags=flags)
            for match in matches:
                thinking_contents.append(match)
            cleaned_text = re.sub(pattern, '', cleaned_text, flags=flags)
        except re.error as e:
            logger.warning(f"提取思考内容时正则表达式错误: {pattern}, {e}")
            continue

    # 清理多余空白
    cleaned_text = re.sub(r'\n{3,}', '\n\n', cleaned_text)
    cleaned_text = cleaned_text.strip()

    return cleaned_text, thinking_contents


def clean_markdown_blocks(text: str) -> str:
    """
    清理markdown代码块标记

    支持格式：
    - ```json ... ```
    - ``` ... ```
    - 多行代码块

    Args:
        text: 包含markdown代码块的文本

    Returns:
        清理后的文本
    """
    if not text:
        return text

    cleaned_text = text.strip()

    # 去除开头的markdown代码块标记
    # 支持 ```json, ```JSON, ```Javascript 等各种语言标记
    if cleaned_text.startswith("```"):
        # 查找第一个换行符的位置
        first_newline = cleaned_text.find('\n')
        if first_newline != -1:
            # 检查第一行是否只是语言标记
            first_line = cleaned_text[:first_newline].strip()
            if first_line.startswith("```"):
                cleaned_text = cleaned_text[first_newline + 1:]
        else:
            # 没有换行符，尝试直接移除开头的 ``` 或 ```json
            cleaned_text = re.sub(r'^```\w*\s*', '', cleaned_text)

    # 去除结尾的 ```
    if cleaned_text.endswith("```"):
        cleaned_text = cleaned_text[:-3]

    cleaned_text = cleaned_text.strip()

    # 移除其他可能嵌入的markdown标识符
    cleaned_text = re.sub(r'^\s*```\w*\s*', '', cleaned_text, flags=re.MULTILINE)
    cleaned_text = re.sub(r'```\s*$', '', cleaned_text, flags=re.MULTILINE)

    return cleaned_text


_NON_JSON_CONTROL = r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"


def clean_control_characters(text: str) -> str:
    """
    移除或转义无效的控制字符

    保留有效的控制字符：\\t \\n \\r
    移除其他控制字符

    Args:
        text: 可能包含控制字符的文本

    Returns:
        清理后的文本
    """
    if not text:
        return text

    # 移除无效的控制字符（保留 \t \n \r）
    cleaned_text = re.sub(_NON_JSON_CONTROL, '', text)

    return cleaned_text


def _reject_json_constant(value: str) -> NoReturn:
    # Python's decoder otherwise accepts NaN and Infinity without repair.
    raise ValueError(f"Non-standard JSON constant: {value}")


_JSON_DECODER = json.JSONDecoder(parse_constant=_reject_json_constant)
# Only used to locate the end of malformed input, including integers that the
# actual decoder will not accept. Values produced here are never returned.
_JSON_BOUNDARY_DECODER = json.JSONDecoder(parse_int=lambda _: 0, strict=False)


def _container_end(text: str, start: int, unclosed: set[int]) -> Optional[int]:
    """Find the extent of a container without promoting any inner values."""
    if start in unclosed:
        return None
    closers: List[Tuple[int, str]] = []
    closer_counts = {"]": 0, "}": 0}
    quote = None
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in ('"', "'"):
            quote = char
        elif char in "[{":
            closer = "]" if char == "[" else "}"
            closers.append((index, closer))
            closer_counts[closer] += 1
        elif char in "]}":
            if char != closers[-1][1] and closer_counts[char]:
                # Close up to the matching opener if an inner closer is missing.
                while closers[-1][1] != char:
                    closer_counts[closers.pop()[1]] -= 1
            # Otherwise consume the closer for the innermost opener anyway.
            # The real decoder still rejects the mismatched delimiters.
            closer_counts[closers.pop()[1]] -= 1
            if not closers:
                return index + 1
    # These openers were outside strings and still had no boundary at EOF.
    # A subsequent probe can skip scanning the same suffix from each of them.
    unclosed.update(index for index, _ in closers)
    return None


def _contains_json_object(value: Any) -> bool:
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            return True
        if isinstance(item, list):
            pending.extend(item)
    return False


class _JsonCandidate(NamedTuple):
    original: str
    normalized: str
    value: Any


# Skip complete quotations before considering their contents as JSON or
# thinking tags. The guards keep contractions and most stray quotes from
# consuming a subsequent JSON key.
_PROSE_QUOTE = (
    r"(?P<quote>(?<![\w\\])(?:"
    r'"(?:[^"\\]|\\[\s\S])*"'
    r"|'(?:[^'\\]|\\[\s\S])*')(?![\w\"'])"
    r"|“[^“”\r\n]*”|‘[^‘’\r\n]*’)"
)
_JSON_START = re.compile(_PROSE_QUOTE + r"|[\[{]")
_JSON_OR_THINKING_START = re.compile(
    _PROSE_QUOTE
    + r"|(?P<thinking>"
    + "|".join(
        f"(?i:{pattern})" if flags & re.IGNORECASE else pattern
        for pattern, flags in ThinkingTagPattern.PATTERNS
    )
    + r")|[\[{]",
    re.DOTALL,
)


# A labeled opening fence or adjacent closing/opening fences mark a separate
# result. Only use these boundaries after decoding and repair fail.
_JSON_FENCE_RESTART = re.compile(
    r"^[ \t]*```[ \t]*(?:json[ \t]*|\r?\n(?:[ \t]*\r?\n)*[ \t]*```[ \t]*)(?=\r?$)",
    re.IGNORECASE | re.MULTILINE,
)


def _opener_before_key_quote(text: str, quote: int, minimum: int) -> Optional[int]:
    opening = quote
    while opening > minimum and text[opening - 1] in "[{ \t\r\n":
        opening -= 1
    opening = _RESPONSE_WHITESPACE.match(text, opening).end()
    return opening if opening < quote and text[opening] in "[{" else None


def _container_after_stray_quote(text: str, match: re.Match[str]) -> Optional[int]:
    quote = match.end() - 1
    if text[match.start()] != '"' or "\n" not in match[0]:
        return None
    opening = _opener_before_key_quote(text, quote, match.start() + 1)
    if opening is not None:
        # A key can start with punctuation or whitespace, so checking only
        # the character after the quote is insufficient across lines.
        try:
            _, key_end = _JSON_DECODER.raw_decode(text, quote)
        except json.JSONDecodeError:
            return None
        if text.startswith(":", _RESPONSE_WHITESPACE.match(text, key_end).end()):
            return opening
    return None


def _repair_json(text: str) -> str:
    return _fix_json_tokens(text, repair_strings=True)


def _repair_candidate(fragment: str) -> Optional[_JsonCandidate]:
    normalized = _repair_json(fragment)
    if normalized != fragment:
        try:
            return _JsonCandidate(fragment, normalized, _JSON_DECODER.decode(normalized))
        except (ValueError, RecursionError):
            pass
    return None


def _fence_inside_container(text: str, start: int, fence: int) -> bool:
    """Whether the fence at `fence` sits inside the container at `start`.

    Returns True only when the container is still open at the fence *and* no
    string is open there. An unterminated string means the fence may belong to
    a later section, so it stays a valid recovery boundary.
    """
    closers: List[str] = []
    quote = None
    escaped = False
    for index in range(start, fence):
        char = text[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in ('"', "'"):
            quote = char
        elif char in "[{":
            closers.append("]" if char == "[" else "}")
        elif char in "]}":
            if closers:
                closers.pop()
            if not closers:
                return False
    return bool(closers) and quote is None


def _select_json_candidate(
    text: str, *, auto_fix: bool, remove_thinking: bool = False, pos: int = 0
) -> Optional[_JsonCandidate]:
    starts = _JSON_OR_THINKING_START if remove_thinking else _JSON_START
    first_array = None
    unclosed: set[int] = set()
    next_fence = 0
    boundary = None
    if pos < len(text) and text[pos] in ('"', "'") and not starts.match(text, pos):
        # An unfinished leading string cannot contain a separate JSON value.
        fence = _JSON_FENCE_RESTART.search(text, pos + 1)
        if fence is None:
            return None
        pos = fence.end()
    while (match := starts.search(text, pos)) is not None:
        start, pos = match.span()
        if match.lastgroup is not None:
            if match.lastgroup == "quote":
                opening = _container_after_stray_quote(text, match)
                if opening is not None:
                    pos = opening
            continue
        try:
            value, pos = _JSON_DECODER.raw_decode(text, start)
        except (ValueError, RecursionError) as error:
            end = _container_end(text, start, unclosed)
            candidate = _repair_candidate(text[start:end]) if end is not None and auto_fix else None
            if candidate is None:
                if start >= next_fence:
                    fence = _JSON_FENCE_RESTART.search(text, start + 1)
                    if (
                        fence is not None
                        and end is None
                        and _fence_inside_container(text, start, fence.start())
                    ):
                        # The fence is content of this damaged container. Its
                        # contents are not results, and nothing after it can be
                        # separated from the container that never closed.
                        return None
                    next_fence = fence.start() if fence else len(text)
                    boundary = None
                if end is None:
                    # Keep recovery inside an incomplete container's section;
                    # its unfinished string must not consume the next fence.
                    if boundary is None:
                        boundary = _ResumeBoundary(text, next_fence)
                    pos = _incomplete_candidate_resume(boundary, start, error)
                else:
                    # Never promote an inner object from an invalid container.
                    pos = min(end, next_fence)
                continue
            pos = end
            value = candidate.value
        else:
            fragment = text[start:pos]
            candidate = _JsonCandidate(fragment, fragment, value)

        # Preserve standalone arrays, but in mixed text prefer an object or
        # an array of actual objects over an earlier array of strings/numbers.
        if (start == 0 and pos == len(text)) or _contains_json_object(value):
            return candidate
        if first_array is None:
            first_array = candidate

    return first_array


def extract_json_content(text: str) -> str:
    """Extract a JSON object or array without treating its strings as syntax."""
    if not text:
        return text
    cleaned_text = text.strip()
    candidate = _select_json_candidate(cleaned_text, auto_fix=True)
    return candidate.original if candidate is not None else cleaned_text


_QUOTED_STRING = r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'"
_NONSTANDARD_CONSTANT = r"(?:True|False|None|NULL|(?i:nan|-?infinity))\b"
_REPAIRABLE_SCALAR = re.compile(_QUOTED_STRING + "|" + _NONSTANDARD_CONSTANT, re.DOTALL)
_JSON_REPAIR_TOKENS = re.compile(
    r"(?P<string>" + _QUOTED_STRING + r")|,\s*(?=[}\]])"
    r"|(?<![\w.+-])(?P<constant>" + _NONSTANDARD_CONSTANT + r")(?=\s*(?:[,}\]]|$))"
    r"|(?P<control>" + _NON_JSON_CONTROL + r")",
    re.DOTALL,
)
_STRING_CONTROL = re.compile(r"\\.|(?P<raw>[\x00-\x1f])", re.DOTALL)


# An invalid bare value followed by a delimiter still belongs to the outer
# container. Mask it only when finding the resume position, never when repairing.
_JSON_RESUME_TOKENS = re.compile(
    _JSON_REPAIR_TOKENS.pattern
    + r"|(?<![\w.+-])(?P<number>[+-]?(?:[0-9]|\.[0-9])[\w.+/-]*)(?=\s*[,}\]])"
    + r"|\b(?P<unknown>[^\W\d]\w*)(?=\s*[,}\]])",
    re.DOTALL,
)


def _mask_resume_token(match: re.Match[str]) -> str:
    # Preserve offsets into the original response. These placeholders are
    # never used to construct the returned result.
    if match.lastgroup == "string":
        placeholder = '""'
    elif match.lastgroup in ("constant", "number", "unknown"):
        placeholder = "0"
    else:
        placeholder = ""
    return placeholder.ljust(len(match[0]))


class _ResumeBoundary:
    """Masked view of one recovery section of the response.

    The whole response is kept and reads stop at `limit`, so repeated section
    recovery never copies a growing prefix.
    """

    def __init__(self, text: str, limit: Optional[int] = None):
        self.full = text
        self.limit = len(text) if limit is None else min(limit, len(text))
        self.start = self.limit
        self.masked = ""

    def section(self, start: int, stop: int) -> str:
        return self.full[start:min(stop, self.limit)]

    def mask_from(self, start: int) -> Tuple[str, int]:
        # If the opener survived masking, it was outside the previous pass's
        # strings and can reuse that suffix. Otherwise mask from it afresh.
        offset = start - self.start
        if offset < 0 or offset >= len(self.masked) or self.masked[offset] != self.full[start]:
            self.start = start
            self.masked = _JSON_RESUME_TOKENS.sub(_mask_resume_token, self.full[start:self.limit])
            offset = 0
        return self.masked, offset


def _incomplete_candidate_resume(
    boundary: _ResumeBoundary, start: int, error: ValueError | RecursionError
) -> int:
    text = boundary.section(0, boundary.limit)
    error_pos = start + 1
    inside_string = False
    if isinstance(error, json.JSONDecodeError):
        error_pos = error.pos
        if error_pos >= len(text) or error.msg == "Unterminated string starting at":
            return len(text)
        # The reported offset can be inside a string or after the valid prefix
        # of a malformed number (for example, 0 in 01 or 1 in 1e+).
        inside_string = error.msg.startswith(("Invalid control character", "Invalid \\"))
        after_digit = error_pos > start and text[error_pos - 1] in "0123456789"
        if not (inside_string or after_digit or _JSON_RESUME_TOKENS.match(text, error_pos)):
            return error_pos

    masked, offset = boundary.mask_from(start)
    try:
        _, end = _JSON_BOUNDARY_DECODER.raw_decode(masked, offset)
    except json.JSONDecodeError as masked_error:
        if masked_error.msg == "Unterminated string starting at" or masked_error.msg.startswith("Invalid \\"):
            return len(text)
        resume = boundary.start + masked_error.pos
        if inside_string and resume > error_pos and text[resume - 1] == '"':
            # A later key quote may look like the end of the damaged string.
            # Only rewind on a separate, labeled result line.
            opening = _opener_before_key_quote(text, resume - 1, error_pos)
            if opening is not None:
                newline = max(text.rfind("\n", error_pos, opening), text.rfind("\r", error_pos, opening))
                if newline != -1 and text[newline + 1:opening].rstrip().endswith((":", "：")):
                    return opening
                return len(text)
        return max(error_pos, resume)
    except RecursionError:
        return len(text)
    return max(error_pos, boundary.start + end)


def _fix_json_tokens(text: str, *, repair_strings: bool) -> str:
    def replace_token(match: re.Match[str]) -> str:
        kind = match.lastgroup
        token = match[0]
        if kind == "constant":
            return token.lower() if token in ("True", "False") else "null"
        if kind == "control":
            return "" if repair_strings else token
        if kind == "string":
            if not repair_strings:
                return token
            # Escape literal C0 controls without deleting source text or touching
            # existing escapes. DEL is valid inside a JSON string as-is.
            token = _STRING_CONTROL.sub(
                lambda char: json.dumps(char[0])[1:-1] if char.lastgroup else char[0],
                token,
            )
            return _convert_single_quotes(token) if token[0] == "'" else token
        return ""  # trailing comma

    return _JSON_REPAIR_TOKENS.sub(replace_token, text)


def fix_common_json_errors(text: str) -> str:
    """
    修复常见的JSON格式错误

    修复项：
    - 尾随逗号
    - 布尔值和null的大小写
    - NaN和Infinity等非标准常量

    Args:
        text: 可能有格式错误的JSON文本

    Returns:
        修复后的JSON文本
    """
    if not text:
        return text

    return _fix_json_tokens(text, repair_strings=False)


def clean_llm_json_response(response_text: str, remove_thinking: bool = True) -> str:
    """
    清理LLM响应中的markdown标识符和其他格式化字符

    支持多种主流LLM模型的返回格式：
    - OpenAI GPT系列
    - Anthropic Claude系列
    - DeepSeek（包括Reasoner思考型模型）
    - 其他OpenAI兼容API

    Args:
        response_text: LLM的原始响应文本
        remove_thinking: 是否移除思考内容标签，默认True

    Returns:
        清理后的JSON字符串
    """
    if not response_text:
        return response_text

    cleaned_text, _ = _parse_llm_json_response(response_text, remove_thinking, auto_fix=True)
    return cleaned_text


_UNPARSED = object()
_RESPONSE_WHITESPACE = re.compile(r"\s*")
# A word after an opening fence can be a language label or a bare JSON scalar.
_OPENING_FENCE = re.compile(
    r"```(?:[ \t]*(?!(?:true|false|null|none|nan|infinity)\b)"
    r"[a-z][\w+-]*(?=\s|```|$))?",
    re.IGNORECASE,
)


def _skip_response_wrappers(
    text: str, pos: int, *, remove_thinking: bool, opening: bool = False
) -> int:
    while True:
        pos = _RESPONSE_WHITESPACE.match(text, pos).end()
        if text.startswith("```", pos):
            pos = _OPENING_FENCE.match(text, pos).end() if opening else pos + 3
            continue
        if remove_thinking:
            match = _JSON_OR_THINKING_START.match(text, pos)
            if match and match.lastgroup == "thinking":
                pos = match.end()
                continue
        return pos


def _parse_llm_json_response(
    response_text: str, remove_thinking: bool, auto_fix: bool
) -> Tuple[str, Any]:
    # Peel wrappers at value boundaries, not inside the source text being parsed.
    text = response_text.strip()
    start = _skip_response_wrappers(text, 0, remove_thinking=remove_thinking, opening=True)
    if start < len(text) and text[start] not in "[{":
        try:
            value, end = _JSON_DECODER.raw_decode(text, start)
        except (ValueError, RecursionError):
            match = _REPAIRABLE_SCALAR.match(text, start)
            if match and _skip_response_wrappers(
                text, match.end(), remove_thinking=remove_thinking
            ) == len(text):
                if auto_fix:
                    normalized = _repair_json(match[0])
                    try:
                        return normalized, _JSON_DECODER.decode(normalized)
                    except (ValueError, RecursionError):
                        pass
                # A malformed standalone string cannot contain a separate
                # JSON result, even when strict parsing rejects the string.
                return match[0], _UNPARSED
        else:
            if _skip_response_wrappers(text, end, remove_thinking=remove_thinking) == len(text):
                return text[start:end], value

    candidate = _select_json_candidate(
        text, auto_fix=auto_fix, remove_thinking=remove_thinking, pos=start
    )
    if candidate is not None:
        return candidate.normalized, candidate.value
    body = text[start:].removesuffix("```").rstrip()
    if auto_fix and body and body[0] not in "[{":
        normalized = _repair_json(body)
        if normalized != body:
            try:
                return normalized, _JSON_DECODER.decode(normalized)
            except (ValueError, RecursionError):
                pass
    return body, _UNPARSED


def safe_parse_llm_json(
    response_text: str,
    fallback_result: Any = None,
    remove_thinking: bool = True,
    auto_fix: bool = True
) -> Any:
    """
    安全解析LLM响应中的JSON，处理markdown代码块和额外文本

    支持特性：
    - 自动移除思考内容标签
    - 清理markdown格式
    - 修复常见JSON错误
    - 多次解析尝试

    Args:
        response_text: LLM的原始响应文本
        fallback_result: 解析失败时的备用结果
        remove_thinking: 是否移除思考内容标签，默认True
        auto_fix: 是否自动修复常见JSON错误，默认True

    Returns:
        解析成功的JSON对象，或者备用结果
    """
    if not response_text:
        return fallback_result

    try:
        _, value = _parse_llm_json_response(response_text, remove_thinking, auto_fix)
        if value is not _UNPARSED:
            return value

        logger.debug(f"JSON解析失败，原始响应（前200字符）: {response_text[:200]}...")
        return fallback_result

    except Exception as e:
        logger.warning(f"JSON解析异常: {e}")
        return fallback_result


def _convert_single_quotes(text: str) -> str:
    """
    谨慎地将JSON中的单引号转换为双引号

    注意：这是一个简化实现，可能在复杂情况下不完全准确

    Args:
        text: JSON文本

    Returns:
        转换后的文本
    """
    if not text:
        return text

    result = []
    in_string = False
    escape_next = False
    string_char = None

    for char in text:
        if escape_next:
            if char == "'" and string_char == "'":
                # Apostrophes need no escape in the converted double-quoted string.
                result[-1] = char
            else:
                result.append(char)
            escape_next = False
            continue

        if char == '\\':
            result.append(char)
            escape_next = True
            continue

        if not in_string:
            if char in ('"', "'"):
                in_string = True
                string_char = char
                result.append('"')  # 统一使用双引号
            else:
                result.append(char)
        else:
            if char == string_char:
                in_string = False
                string_char = None
                result.append('"')  # 统一使用双引号
            elif char == '"' and string_char == "'":
                # 在单引号字符串中遇到双引号，需要转义
                result.append('\\"')
            else:
                result.append(char)

    return ''.join(result)


def safe_json_loads_with_fallback(response_text: str, fallback: Any = None) -> Any:
    """
    带备用结果的安全JSON解析（简化版本，向后兼容）

    Args:
        response_text: 响应文本
        fallback: 备用结果

    Returns:
        解析结果或备用结果
    """
    return safe_parse_llm_json(response_text, fallback_result=fallback)


def parse_llm_json_with_provider(
    response_text: str,
    provider: LLMProvider = LLMProvider.GENERIC,
    fallback_result: Any = None
) -> Any:
    """
    根据LLM提供商类型解析JSON响应

    不同提供商可能有不同的响应格式特点：
    - OpenAI: 标准markdown代码块
    - Anthropic: 可能包含<thought>标签
    - DeepSeek: 可能包含<thinking>标签

    Args:
        response_text: LLM响应文本
        provider: LLM提供商类型
        fallback_result: 备用结果

    Returns:
        解析后的JSON对象
    """
    # 根据提供商类型决定是否移除思考内容
    # 对于思考型模型，默认移除思考内容
    remove_thinking = True

    if provider == LLMProvider.DEEPSEEK:
        # DeepSeek可能有Reasoner模型，始终移除思考内容
        remove_thinking = True
    elif provider == LLMProvider.ANTHROPIC:
        # Claude可能有thought标签
        remove_thinking = True
    elif provider == LLMProvider.OPENAI:
        # OpenAI通常没有思考标签，但为了安全起见也移除
        remove_thinking = True

    return safe_parse_llm_json(
        response_text,
        fallback_result=fallback_result,
        remove_thinking=remove_thinking
    )


def detect_llm_provider(model_name: str) -> LLMProvider:
    """
    根据模型名称检测LLM提供商

    Args:
        model_name: 模型名称

    Returns:
        LLM提供商枚举
    """
    if not model_name:
        return LLMProvider.GENERIC

    model_lower = model_name.lower()

    if 'deepseek' in model_lower:
        return LLMProvider.DEEPSEEK
    elif 'claude' in model_lower:
        return LLMProvider.ANTHROPIC
    elif any(model in model_lower for model in ['gpt-', 'text-', 'davinci', 'openai']):
        return LLMProvider.OPENAI
    else:
        return LLMProvider.GENERIC


def validate_json_structure(
    data: Any,
    required_fields: Optional[List[str]] = None,
    expected_type: Optional[type] = None
) -> Tuple[bool, str]:
    """
    验证JSON数据结构

    Args:
        data: 要验证的数据
        required_fields: 必需的字段列表
        expected_type: 期望的数据类型

    Returns:
        (是否有效, 错误消息)
    """
    if data is None:
        return False, "数据为空"

    if expected_type and not isinstance(data, expected_type):
        return False, f"期望类型 {expected_type.__name__}，实际类型 {type(data).__name__}"

    if required_fields and isinstance(data, dict):
        missing = [field for field in required_fields if field not in data]
        if missing:
            return False, f"缺少必需字段: {', '.join(missing)}"

    return True, ""


# 导出的公共函数
__all__ = [
    'clean_llm_json_response',
    'safe_parse_llm_json',
    'safe_json_loads_with_fallback',
    'remove_thinking_content',
    'extract_thinking_content',
    'clean_markdown_blocks',
    'fix_common_json_errors',
    'parse_llm_json_with_provider',
    'detect_llm_provider',
    'validate_json_structure',
    'LLMProvider',
    'ThinkingTagPattern',
]
