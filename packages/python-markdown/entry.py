import json
import markdown

def transform(request: str) -> str:
    """Render Markdown with optional upstream bundled extensions through JSON."""
    data = json.loads(request)
    if not isinstance(data, dict) or not isinstance(data.get('text'), str):
        raise TypeError('request must contain a string text')
    extensions = data.get('extensions', [])
    allowed = {'tables', 'fenced_code', 'sane_lists', 'nl2br', 'smarty', 'md_in_html', 'def_list', 'abbr', 'footnotes', 'attr_list', 'toc'}
    if not isinstance(extensions, list) or any(item not in allowed for item in extensions):
        raise ValueError('unsupported extension')
    loaded = [__import__('markdown.extensions.' + name, fromlist=['makeExtension']).makeExtension() for name in extensions]
    return markdown.markdown(data['text'], extensions=loaded, output_format='xhtml')
