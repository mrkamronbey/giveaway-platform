import pytest

from app.services.default_messages import DEFAULT_MESSAGES
from app.services.telegram_html import html_error, is_html_message


@pytest.mark.parametrize("key", [k for k in DEFAULT_MESSAGES if is_html_message(k)])
def test_default_messages_are_valid(key):
    assert html_error(DEFAULT_MESSAGES[key]["text"]) is None


@pytest.mark.parametrize("text", [
    "oddiy matn & belgi > {first_name}", "<b>a <i>b</i></b>", '<a href="https://t.me/x?a=1&b=2">x</a>',
    '<span class="tg-spoiler">x</span>', "<blockquote expandable>x</blockquote>", '<pre><code class="language-py">x</code></pre>',
    '<tg-emoji emoji-id="5368324170671202286">👍</tg-emoji>', "&lt;b&gt;",
])
def test_valid(text):
    assert html_error(text) is None


@pytest.mark.parametrize("text", ["<b>x", "x</b>", "<b><i>x</b></i>", "<p>x</p>", "<br>", "a < b", "<b", "<span>x</span>", "<3"])
def test_invalid(text):
    assert html_error(text)
