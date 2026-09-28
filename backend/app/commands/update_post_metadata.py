"""Preview/apply a reviewed metadata manifest; back up before mutation."""
import argparse
import json
from pathlib import Path
import sys
from fastapi import HTTPException
from app.database import SessionLocal
from app.commands.import_markdown import write_report
from app.services.post_metadata import MetadataChange, preview_metadata_changes, apply_metadata_changes


def main(argv=None, session_factory=SessionLocal):
    parser=argparse.ArgumentParser(description='Correct explicit published-post metadata')
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--author-id',type=int,required=True)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--backup',type=Path)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--preview',action='store_true');mode.add_argument('--apply',action='store_true')
    args=parser.parse_args(argv)
    if args.apply and not args.backup: parser.error('--apply requires --backup')
    if args.apply and args.backup.exists(): parser.error('Choose a new backup path; existing backups are not overwritten')
    try:
        changes=[MetadataChange.model_validate(value) for value in json.loads(args.manifest.read_text())['changes']]
        report=preview_metadata_changes(changes,args.author_id,session_factory)
        if args.apply:
            write_report(args.backup,report.model_dump())
            report=apply_metadata_changes(changes,args.author_id,session_factory)
        write_report(args.report,report.model_dump())
        print(f'{len(report.items)} metadata corrections; report: {args.report}')
        return 0
    except (ValueError,OSError,HTTPException) as exc:
        print(f'Metadata cleanup stopped: {exc.detail if isinstance(exc,HTTPException) else exc}',file=sys.stderr)
        return 2

if __name__=='__main__': raise SystemExit(main())
