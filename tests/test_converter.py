from src.converter import content_hash, filename, html_to_markdown, slugify, to_markdown
from src.models import Article

URL = "https://support.optisigns.com/hc/en-us/articles/1-Test"


def _article(html: str, title: str = "Test") -> Article:
    return Article(id=1, title=title, url=URL, html=html)


def test_headings_are_atx():
    md = html_to_markdown("<h2>Setup</h2><h3>Details</h3>")
    assert "## Setup" in md and "### Details" in md


def test_ordered_and_nested_lists_preserved():
    md = html_to_markdown("<ol><li>One</li><li>Two<ul><li>Sub</li></ul></li></ol>")
    assert "1. One" in md and "2. Two" in md
    assert "- Sub" in md


def test_code_block_fenced_with_real_language_only():
    md = html_to_markdown('<pre><code class="language-bash">echo  hi\n</code></pre>')
    assert "```bash\necho  hi\n```" in md
    auto = html_to_markdown('<pre><code class="language-auto">x = 1</code></pre>')
    assert "```\nx = 1\n```" in auto


def test_links_kept_including_relative():
    md = html_to_markdown(
        '<a href="#Setup">Jump</a> <a href="/hc/en-us/articles/2">Other</a> '
        '<a href="https://x.test">Abs</a>'
    )
    assert "[Jump](#Setup)" in md
    assert "[Other](/hc/en-us/articles/2)" in md
    assert "[Abs](https://x.test)" in md


def test_images_keep_alt_and_src():
    md = html_to_markdown('<img src="https://x.test/a.png" alt="Screens page">')
    assert "![Screens page](https://x.test/a.png)" in md


def test_scripts_styles_removed():
    md = html_to_markdown("<p>Keep</p><script>alert(1)</script><style>p{}</style>")
    assert "Keep" in md and "alert" not in md and "p{}" not in md


def test_iframe_becomes_link():
    md = html_to_markdown('<iframe src="//www.youtube.com/embed/abc"></iframe>')
    assert "[Video](https://www.youtube.com/embed/abc)" in md


def test_ui_arrows_and_bold_labels_preserved():
    md = html_to_markdown("<p>Go to <strong>Files/Assets</strong> → <strong>Apps</strong></p>")
    assert "**Files/Assets** → **Apps**" in md


def test_line_break_survives_normalization():
    md = to_markdown(_article("<p>a<br>b</p>"))
    assert "a\\\nb" in md


def test_file_has_title_and_url_top_and_bottom():
    md = to_markdown(_article("<p>Body</p>", title="My Title"))
    lines = md.splitlines()
    assert lines[0] == "# My Title"
    assert lines[2] == f"Article URL: {URL}"
    assert lines[-1] == f"Article URL: {URL}"
    assert md.endswith("\n") and not md.endswith("\n\n")


def test_normalization_is_whitespace_stable():
    a = to_markdown(_article("<p>Body</p>\r\n\n\n\n<p>More&nbsp;text   </p>"))
    b = to_markdown(_article("<p>Body</p><p>More text</p>"))
    assert a == b
    assert "\n\n\n" not in a


def test_slugify_rules():
    assert slugify("How to Use YouTube with OptiSigns!") == "how-to-use-youtube-with-optisigns"
    assert slugify("Café & Résumé") == "cafe-resume"
    assert slugify("???") == "article"
    long = slugify("word " * 40)
    assert len(long) <= 60 and not long.endswith("-")


def test_filename_uses_id_and_slug():
    assert filename(_article("", title="Hello World")) == "1-hello-world.md"


def test_hash_stable_and_sensitive():
    md = to_markdown(_article("<p>Body</p>"))
    assert content_hash(md) == content_hash(to_markdown(_article("<p>Body</p>")))
    assert content_hash(md) != content_hash(to_markdown(_article("<p>Body!</p>")))
    assert len(content_hash(md)) == 64
