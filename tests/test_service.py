from app.utils import render_template


def test_render_template_substitution():
    template = 'Hello {{name}}, order {{order_id}} is ready.'
    data = {'name': 'Alice', 'order_id': '12345'}
    rendered = render_template(template, data)
    assert rendered == 'Hello Alice, order 12345 is ready.'
