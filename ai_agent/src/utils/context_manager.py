"""
上下文窗口管理器
使用 cl100k_base 编码精确计算 token 数
当消息历史超出上下文窗口时，裁剪最旧的中间轮次，保留系统提示和最近几轮
"""

import tiktoken

# cl100k_base 是 GPT-4 / gpt-oss 系列使用的编码器
_ENCODING = tiktoken.get_encoding("cl100k_base")

# 每条消息的固定开销（role + 分隔符），参考 OpenAI 官方计算方式
_TOKENS_PER_MESSAGE = 4
_TOKENS_PER_REPLY_OVERHEAD = 3  # 每次回复有 3 token 的起始开销


def count_tokens(text: str) -> int:
    """精确计算一段文本的 token 数"""
    return len(_ENCODING.encode(text))


def count_messages_tokens(messages: list[dict]) -> int:
    """
    计算整个消息列表的 token 总数
    公式参考：https://platform.openai.com/docs/guides/conversations/managing-conversations
    """
    total = _TOKENS_PER_REPLY_OVERHEAD
    for msg in messages:
        total += _TOKENS_PER_MESSAGE
        total += count_tokens(msg.get("content", ""))
    return total


def trim_messages(
    messages: list[dict],
    context_window: int,
    max_output_tokens: int,
) -> list[dict]:
    """
    裁剪消息列表，确保输入 token 数不超过 (context_window - max_output_tokens)

    裁剪策略（保留重要信息）：
    - messages[0]：system prompt，永远保留
    - messages[1]：初始题目 + 测试框架，永远保留
    - messages[2:]：各轮迭代的 assistant + user 消息对，从最旧的开始删
    - 至少保留最后 2 轮（4 条消息），避免模型失去上下文

    :param messages: 当前完整消息列表
    :param context_window: 模型上下文窗口（token 数），如 131072
    :param max_output_tokens: 为输出预留的 token 数，如 32768
    :return: 裁剪后的消息列表
    """
    # 输入可用的最大 token 数
    max_input_tokens = context_window - max_output_tokens

    # 已在窗口内，无需裁剪
    if count_messages_tokens(messages) <= max_input_tokens:
        return messages

    # 固定保留：system(0) + 初始题目(1)
    fixed = messages[:2]
    # 可裁剪部分：后续所有迭代消息
    middle = messages[2:]

    # 迭代消息以 [assistant, user] 为一对，每两条是一轮
    # 从最旧的一对开始删除，直到满足 token 限制
    # 至少保留最后 2 轮（4 条消息）
    MIN_KEEP_PAIRS = 2

    while len(middle) > MIN_KEEP_PAIRS * 2:
        # 删掉最旧的一对（assistant + user）
        middle = middle[2:]
        if count_messages_tokens(fixed + middle) <= max_input_tokens:
            break

    trimmed = fixed + middle
    trimmed_count = count_messages_tokens(trimmed)

    return trimmed


def describe_tokens(
    messages: list[dict], context_window: int, max_output_tokens: int
) -> str:
    """返回当前 token 使用情况的描述字符串，用于日志"""
    used = count_messages_tokens(messages)
    budget = context_window - max_output_tokens
    pct = used / budget * 100
    return f"输入 {used:,} / {budget:,} tokens ({pct:.1f}%)"
