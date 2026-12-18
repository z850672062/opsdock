from app.services.bookmarks import parse_bookmarks_html


def test_parse_nested_and_entities():
    html = """<DL><p>
<DT><H3>Bookmarks Bar</H3>
<DL><p>
<DT><A HREF="https://a.example.com">A &amp; B</A>
<DT><H3>网络</H3>
<DL><p>
<DT><A HREF='https://b.example.com/path?x=1&amp;y=2'>B</A>
</DL><p>
</DL><p>
</DL><p>"""
    items = parse_bookmarks_html(html)
    assert [(i.title, i.url, i.folder) for i in items] == [
        ("A & B", "https://a.example.com", ""),
        ("B", "https://b.example.com/path?x=1&y=2", "网络"),
    ]


def test_skip_invalid_and_duplicates():
    html = """<DL><p>
<DT><A HREF="javascript:alert(1)">X</A>
<DT><A HREF="https://dup.example.com">one</A>
<DT><A HREF="https://dup.example.com">two</A>
<DT><A HREF="place:type=6">ff</A>
</DL><p>"""
    items = parse_bookmarks_html(html)
    assert len(items) == 1 and items[0].title == "one"
