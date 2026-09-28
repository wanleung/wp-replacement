"""Trusted local management command. HTTP clients use the authenticated API."""
import argparse
import json
import os
from pathlib import Path
import sys
from fastapi import HTTPException
from pydantic import ValidationError
from app.database import SessionLocal
from app.models import WPUser
from app.schemas.markdown import ImportRequest
from app.services.markdown_import import preview_import, apply_import


def load_manifest(path: Path) -> ImportRequest:
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data.get('items'), list) or not 1 <= len(data['items']) <= 100:
        raise ValueError('Manifest must contain 1–100 items')
    total = 0
    for item in data['items']:
        source_file = item.pop('source_file', None)
        if source_file is not None:
            if 'markdown_source' in item: raise ValueError('Specify source_file or markdown_source, not both')
            source = path.parent / source_file
            if source.stat().st_size > 1_048_576: raise ValueError(f'{source.name} exceeds 1 MiB')
            item.setdefault('filename', source.name)
            item['markdown_source'] = source.read_text(encoding='utf-8-sig')
        total += len(item.get('markdown_source', '').encode('utf-8'))
        if total > 10 * 1_048_576: raise ValueError('Batch exceeds 10 MiB')
    return ImportRequest.model_validate(data)


def write_report(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        os.fchmod(stream.fileno(), 0o600)
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def main(argv=None, session_factory=SessionLocal):
    parser = argparse.ArgumentParser(description='Preview or apply a Markdown draft import')
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--author-id', type=int, required=True)
    parser.add_argument('--report', type=Path, required=True)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--preview', action='store_true')
    modes.add_argument('--apply', action='store_true')
    parser.add_argument('--expected-preview-hash')
    args = parser.parse_args(argv)
    if args.apply and not args.expected_preview_hash:
        parser.error('--apply requires --expected-preview-hash from a reviewed preview')
    try:
        request = load_manifest(args.manifest)
        if args.preview:
            with session_factory() as db:
                result = preview_import(db, request, db.get(WPUser, args.author_id))
        else:
            result = apply_import(request, args.author_id, args.expected_preview_hash, session_factory)
        data = result.model_dump()
        data['author_id'] = args.author_id
        write_report(args.report, data)
        print(f'{"Preview" if args.preview else "Import"}: {len(result.items)} files. Report: {args.report}')
        return 0
    except (HTTPException, ValueError, OSError, ValidationError) as exc:
        detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
        print(f'Import stopped: {detail}', file=sys.stderr)
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
