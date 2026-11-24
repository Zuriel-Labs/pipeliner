"""Render a standalone PM review packet from evidence, never an approval record."""
import argparse
from html import escape
import json
from pathlib import Path
from string import Template


def render(data):
    def text(key):
        value = data[key]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f'{key} must contain text')
        return escape(value)

    def items(key, checks=False):
        values = data[key]
        if not isinstance(values, list) or (not values and key != 'human_findings'):
            raise ValueError(f'{key} must be a list of evidence or an explicit limitation')
        lines = []
        for value in values:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f'empty {key} item')
            v = escape(value)
            if checks:
                v = f'<label><input type="checkbox">{v}</label>'
            lines.append(f'<li>{v}</li>')
        return '<ul>' + ''.join(lines) + '</ul>' if lines else '<p>None recorded.</p>'

    sections = [('QA findings and remediation', items('qa')), ('Expected outcome after approval', text('outcome')),
                ('Candidate under review', '<dl>' + ''.join(f'<dt>{k.capitalize()}</dt><dd>{text(k)}</dd>' for k in ('issue','scope','version','build','environment')) + '</dl>'),
                ('Testing checklist', items('checklist', True)), ('Observed evidence', items('evidence')),
                ('Limitations and untested behavior', items('limitations')), ('Human findings', items('human_findings')),
                ('PM decision', f'Reply with approval for {text("build")} or feedback. Checking boxes here does not record approval.')]
    template = Path(__file__).resolve().parents[1] / 'templates' / 'showcase.html'
    return Template(template.read_text(encoding='utf-8')).substitute(title=text('title'), sections=''.join(f'<section><h2>{h}</h2>{v}</section>' for h,v in sections))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path, help='new HTML file; existing packets are preserved')
    args = parser.parse_args()
    try:
        content = render(json.loads(args.input.read_text(encoding='utf-8')))
        with args.output.open('x', encoding='utf-8') as out:
            out.write(content)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(1, f'Cannot generate showcase: {exc}\n')

if __name__ == '__main__':
    main()
